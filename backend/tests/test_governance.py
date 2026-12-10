import json
import shutil
from datetime import date

import numpy as np
import pytest
from fastapi.testclient import TestClient

from quantech.api import rebalancing
from quantech.api.main import app
from quantech.config import ROOT
from quantech.governance import service
from quantech.governance.models import GovernanceSelection

client = TestClient(app)
STRICT = {"X-Quantech-Governance-Mode": "enforce"}
AS_OF = date(2026, 12, 9)


@pytest.fixture(autouse=True)
def fixed_review_clock(monkeypatch):
    monkeypatch.setattr(service, "today", lambda: date(2026, 12, 10))


def test_policy_exposures_reconcile_and_current_breaches_remain_diagnosable():
    result = service.assess({"TCS.NS": .5, "INFY.NS": .2, "HDFCBANK.NS": .3}, AS_OF, GovernanceSelection(mode="enforce"))
    assert result.sector_weights == pytest.approx({"it": .7, "banking": .3})
    assert result.unmapped_weight == 0
    assert result.exposure_status == "breached"
    checks = {c.name: c for c in result.exposure_checks}
    assert checks["hhi"].actual == pytest.approx(.38)
    assert all(c.passed is False for c in checks.values())
    assert result.operation_allowed["risk"] and result.operation_allowed["classify"]
    assert result.operation_allowed["recommend"]
    assert not result.operation_allowed["liquidity"]  # Verified turnover currently ends 8 December.


def test_unknown_mapping_and_excluded_sleeves_never_reweight_the_portfolio():
    result = service.assess({"TCS.NS": .6, "UNMAPPED": .4}, AS_OF, GovernanceSelection(mode="enforce"))
    assert result.weights["TCS.NS"] == .6
    assert result.unmapped_weight == .4
    assert result.exposure_status == "unknown"
    assert all(not allowed for allowed in result.operation_allowed.values())
    excluded = service.assess({"TCS.NS": .6, "LIQUIDBEES.NS": .4}, AS_OF, GovernanceSelection(mode="enforce"))
    assert excluded.unmapped_weight == 0
    assert not excluded.operation_allowed["classify"] and not excluded.operation_allowed["simulate"]
    assert excluded.operation_allowed["stress"]


def test_model_trust_matches_measured_baselines_and_has_no_production_approval():
    result = client.get("/governance/status")
    assert result.status_code == 200, result.text
    status = result.json()
    trust = status["model_trust"]
    assert status["status"] == "research_only"
    assert not trust["production_approved"] and trust["experimental"]
    assert trust["calibration"] == "uncalibrated"
    scores = {s["model"]: s for s in trust["comparisons"]}
    assert scores["Persistence"]["holdout_macro_f1"] > scores["LightGBM"]["holdout_macro_f1"]
    assert trust["backtest_windows"] == 3 and trust["backtest_observations"] == 227
    assert "baseline_outperforms_prototype" in {f["code"] for f in status["findings"]}
    assert all(not enabled for enabled in status["policy"]["optional_extensions"].values())


def test_production_gate_is_explicit_and_diagnostic_limits_do_not_block_by_themselves():
    body = {"weights": {"TCS.NS": 1}, "as_of": str(AS_OF)}
    assert client.post("/portfolio/classify", json=body, headers=STRICT).status_code == 200
    rejected = client.post("/portfolio/classify", json=body, headers={**STRICT, "X-Quantech-Require-Production-Model": "true"})
    assert rejected.status_code == 409
    assert rejected.headers["X-Quantech-Governance-Status"] == "blocked"
    assert "production_model_required" in {f["code"] for f in rejected.json()["detail"]["governance"]["findings"]}
    advisory = client.post("/portfolio/classify", json=body, headers={"X-Quantech-Require-Production-Model": "true"})
    assert advisory.status_code == 200
    assert advisory.headers["X-Quantech-Governance-Status"] == "review_required"


def test_age_and_portfolio_snapshot_failures_are_operation_specific(monkeypatch):
    monkeypatch.setattr(service, "today", lambda: date(2026, 12, 20))
    body = {"weights": {"TCS.NS": 1}, "as_of": str(AS_OF)}
    assert client.post("/portfolio/classify", json=body, headers=STRICT).status_code == 409
    assert client.post("/portfolio/classify", json=body).status_code == 200
    review = service.assess({"TCS.NS": 1}, AS_OF, GovernanceSelection(mode="enforce"))
    assert not review.operation_allowed["simulate"]
    assert review.operation_allowed["replay"] and review.operation_allowed["stress"]
    monkeypatch.setattr(service, "today", lambda: date(2026, 12, 10))
    rejected = client.post("/portfolio/classify", json=body, headers={**STRICT, "X-Quantech-Portfolio-Snapshot": "0" * 64})
    assert rejected.status_code == 409
    assert "portfolio_snapshot_stale" in rejected.text


def test_enforced_optimizer_caps_cannot_be_weakened_by_request_overrides():
    assets = json.loads((ROOT / "artifacts/classifier/metadata.json").read_text())["assets"]
    response = client.post("/portfolio/recommend", headers={**STRICT, "X-Quantech-Governance-Profile": "conservative"}, json={
        "weights": dict.fromkeys(assets, 1 / len(assets)), "profile": "High", "max_asset": 1, "max_sector": 1, "max_volatility": .8,
    })
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["constraints"]["max_asset"] == .25
    assert data["constraints"]["max_sector"] == .4
    assert any(a["weights"] is not None for a in data["allocations"])
    for allocation in data["allocations"]:
        if allocation["weights"]:
            checks, _, _ = service.exposure_review(allocation["weights"], GovernanceSelection(profile="conservative"))
            assert all(c.passed for c in checks)


def test_hhi_rejects_optimizer_and_counterfactual_outputs_independently(monkeypatch):
    assets = json.loads((ROOT / "artifacts/classifier/metadata.json").read_text())["assets"]
    vector = np.array([.25 if a in ("GOLDBEES.NS", "RELIANCE.NS", "TCS.NS", "HDFCBANK.NS") else 0 for a in assets])
    monkeypatch.setattr(rebalancing, "optimize", lambda covariance, sectors, limits, method, *args: (vector.copy(), method))
    headers = {**STRICT, "X-Quantech-Governance-Profile": "conservative"}
    weights = dict(zip(assets, vector.tolist(), strict=True))
    recommendation = client.post("/portfolio/recommend", headers=headers, json={"weights": weights, "profile": "High"})
    assert recommendation.status_code == 200
    assert all(a["status"] == "governance_rejected" and a["weights"] is None for a in recommendation.json()["allocations"])
    counterfactual = client.post("/portfolio/counterfactual", headers=headers, json={"weights": weights, "target_tier": "High"})
    assert counterfactual.status_code == 409, counterfactual.text
    assert counterfactual.json()["detail"]["code"] == "governance_output_rejected"
    assert counterfactual.headers["X-Quantech-Governance-Status"] == "blocked"
    assert counterfactual.headers["X-Quantech-Policy-Sha256"] == service.policy()[1]
    assert "hhi" in counterfactual.text


def _copy_evidence(destination):
    paths = {relative for relative, _ in service.EVIDENCE.values()}
    for relative in list(paths):
        payload = json.loads((ROOT / relative).read_text(encoding="utf-8"))
        paths.update(payload["input_hashes"])
    paths.update({"config/governance.yaml", "config/scenarios.yaml", "artifacts/backtest/prices.json",
                  "artifacts/classifier/model.txt", "artifacts/classifier/prices.json", "artifacts/classifier/shap_global.json"})
    for relative in paths:
        target = destination / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / relative, target)


def test_actual_stale_evidence_blocks_affected_requests_and_preserves_unrelated_tools(tmp_path, monkeypatch):
    _copy_evidence(tmp_path)
    monkeypatch.setattr(service, "ROOT", tmp_path)
    path = tmp_path / "data/price_repairs.json"
    path.write_text(path.read_text(encoding="utf-8") + "\n ", encoding="utf-8")
    status = client.get("/governance/status")
    assert status.status_code == 200
    evidence = {r["name"]: r["status"] for r in status.json()["evidence"]}
    assert evidence["quality"] == evidence["classifier"] == "stale"
    assert client.post("/portfolio/classify", json={"weights": {"TCS.NS": 1}}, headers=STRICT).status_code == 409
    assert client.post("/stress/sectors", json={"positions_inr": {"TCS.NS": 100}, "shocks": {"it": -.3}}, headers=STRICT).status_code == 200


def test_missing_invalid_and_broken_policy_are_reported_without_false_green(tmp_path, monkeypatch):
    _copy_evidence(tmp_path)
    monkeypatch.setattr(service, "ROOT", tmp_path)
    quality = tmp_path / "artifacts/data_quality.json"
    quality.unlink()
    assert next(e for e in client.get("/governance/status").json()["evidence"] if e["name"] == "quality")["status"] == "missing"
    quality.write_text("{}", encoding="utf-8")
    assert next(e for e in client.get("/governance/status").json()["evidence"] if e["name"] == "quality")["status"] == "invalid"
    (tmp_path / "config/governance.yaml").write_text("broken: true", encoding="utf-8")
    assert client.get("/governance/status").status_code == 503
    assert client.post("/portfolio/classify", json={"weights": {"TCS.NS": 1}}, headers=STRICT).status_code == 503


def test_repeated_assessments_have_stable_ids_and_profiles_change_identity():
    first = service.assess({"TCS.NS": .6, "HDFCBANK.NS": .4}, AS_OF, GovernanceSelection())
    reordered = service.assess({"HDFCBANK.NS": .4, "TCS.NS": .6}, AS_OF, GovernanceSelection())
    changed = service.assess(first.weights, AS_OF, GovernanceSelection(profile="conservative"))
    assert first.assessment_id == reordered.assessment_id
    assert first.assessment_id != changed.assessment_id
    assert first.portfolio_fingerprint == changed.portfolio_fingerprint


def test_optional_api_keys_are_not_required_for_core_research(monkeypatch):
    for variable in ("OPENAI_API_KEY", "NEWS_API_KEY", "FINNHUB_API_KEY"):
        monkeypatch.delenv(variable, raising=False)
    status = client.get("/governance/status")
    assert status.status_code == 200
    assert status.json()["policy"]["optional_extensions"] == {"dynamic_allocation": False, "news": False}
    assert client.post("/portfolio/classify", json={"weights": {"TCS.NS": 1}}).status_code == 200


@pytest.mark.parametrize("headers", [{"X-Quantech-Governance-Mode": "approve"}, {"X-Quantech-Governance-Profile": "fake"},
                                     {"X-Quantech-Portfolio-Snapshot": "short"}])
def test_invalid_header_controls_are_rejected(headers):
    assert client.post("/portfolio/classify", json={"weights": {"TCS.NS": 1}}, headers=headers).status_code == 422
