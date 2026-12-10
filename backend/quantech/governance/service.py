"""Stateless evidence-backed policy review. No trade authorization or persistence."""

import hashlib
import json
from datetime import date, datetime
from functools import lru_cache
from math import isfinite
from typing import Any
from zoneinfo import ZoneInfo

import pandas as pd
import yaml

from quantech.config import ROOT
from quantech.fingerprints import text_sha256
from quantech.governance.models import (
    Evidence, ExposureCheck, Finding, GovernanceAssessment, GovernancePolicy,
    GovernanceSelection, GovernanceStatus, ModelScore, ModelTrust,
)

OPERATIONS = ["risk", "classify", "recommend", "counterfactual", "liquidity", "stress", "simulate", "replay"]
EVIDENCE: dict[str, tuple[str, dict[str, type[Any]]]] = {
    "quality": ("artifacts/data_quality.json", {"checks": list, "unresolved": list, "return_universe_ready": bool}),
    "classifier": ("artifacts/classifier/metadata.json", {"assets": list, "as_of": str, "model_sha256": str, "panel_sha256": str}),
    "validation": ("artifacts/validation_report.json", {"comparison": list, "holdout": dict, "distinct_dates": int}),
    "history": ("artifacts/backtest/snapshot.json", {"panel_sha256": str}),
    "turnover": ("artifacts/turnover.json", {"sessions": list, "histories_inr": dict}),
    "backtest": ("artifacts/backtest/report.json", {"episodes": list, "assets": list}),
    "regimes": ("artifacts/phase8/regimes.json", {"points": list, "fits": list, "as_of": str}),
}
DEPENDENCIES = {
    "quality": ["risk", "classify", "recommend", "counterfactual", "simulate", "replay"],
    "classifier": ["risk", "classify", "recommend", "counterfactual"],
    "history": ["simulate", "replay"], "turnover": ["liquidity"],
    "validation": ["classify", "counterfactual"], "backtest": [], "regimes": [],
}


def today() -> date:
    return datetime.now(ZoneInfo("Asia/Kolkata")).date()


def policy() -> tuple[GovernancePolicy, str]:
    path = ROOT / "config/governance.yaml"
    return GovernancePolicy.model_validate(yaml.safe_load(path.read_text(encoding="utf-8"))), text_sha256(path)


@lru_cache(maxsize=24)
def _json(raw: str) -> dict[str, Any]:
    def nonfinite(value: str) -> Any:
        raise ValueError("Nonfinite JSON constant: " + value)
    result = json.loads(raw, parse_constant=nonfinite)
    if not isinstance(result, dict):
        raise ValueError("Expected a JSON object.")
    return result


def _evidence(name: str, hashes: dict[str, str | None]) -> tuple[Evidence, dict[str, Any]]:
    relative, required = EVIDENCE[name]
    path = ROOT / relative
    if not path.exists():
        return Evidence(name=name, path=relative, status="missing", sha256=None, message="Evidence file is missing."), {}
    digest = text_sha256(path)
    try:
        payload = _json(path.read_text(encoding="utf-8"))
        if any(not isinstance(payload.get(key), kind) for key, kind in required.items()):
            raise ValueError("Required evidence fields are absent or invalid.")
        if name == "classifier":
            for key in ("as_of", "training_feature_start", "training_feature_end", "label_data_through"):
                date.fromisoformat(payload[key])
            if not payload["assets"] or any(not isinstance(a, str) for a in payload["assets"]):
                raise ValueError("Classifier asset coverage is invalid.")
            if not all(isinstance(payload[k], bool) for k in ("experimental", "production_approved")):
                raise ValueError("Model approval flags must be booleans.")
        if name == "quality" and any(not isinstance(c, dict) or not {"name", "status", "detail"}.issubset(c) for c in payload["checks"]):
            raise ValueError("Quality check records are incomplete.")
        if name == "validation":
            if not payload["comparison"]:
                raise ValueError("Model comparison evidence is empty.")
            for row in payload["comparison"]:
                values = [row["macro_f1_mean"], row["macro_f1_std"], payload["holdout"][row["model"]]["macro_f1"]]
                if not all(isfinite(v) and 0 <= v <= 1 for v in values):
                    raise ValueError("Model comparison scores are invalid.")
        if name == "backtest" and (not payload["episodes"] or any(not isinstance(e.get("observations"), int) or e["observations"] < 1 for e in payload["episodes"])):
            raise ValueError("Backtest windows are invalid.")
        if name == "turnover":
            sessions = payload["sessions"]
            if len(sessions) < 20 or sessions != sorted(set(sessions)):
                raise ValueError("Turnover requires ordered verified sessions.")
            for session in sessions:
                date.fromisoformat(session)
            if any(len(v) != len(sessions) or any(not isfinite(x) or x < 0 for x in v) for v in payload["histories_inr"].values()):
                raise ValueError("Turnover histories are not aligned nonnegative observations.")
        expected = dict(payload["input_hashes"])
        if not expected:
            raise ValueError("Input fingerprints are missing.")
        if name == "classifier":
            expected.update({"artifacts/classifier/model.txt": payload["model_sha256"],
                             "artifacts/classifier/prices.json": payload["panel_sha256"],
                             "artifacts/classifier/shap_global.json": payload["global_shap_sha256"]})
        if name == "history":
            expected["artifacts/backtest/prices.json"] = payload["panel_sha256"]
        for source, expected_hash in expected.items():
            target = (ROOT / source).resolve()
            if not target.is_relative_to(ROOT.resolve()) or not isinstance(expected_hash, str) or len(expected_hash) != 64:
                raise ValueError("Invalid input fingerprint.")
            if source not in hashes:
                hashes[source] = text_sha256(target) if target.is_file() else None
            if hashes[source] != expected_hash:
                return Evidence(name=name, path=relative, status="stale", sha256=digest,
                                message="Input fingerprint mismatch: " + source), {}
        return Evidence(name=name, path=relative, status="verified", sha256=digest,
                        message="Evidence structure and recorded input fingerprints verified."), payload
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return Evidence(name=name, path=relative, status="invalid", sha256=digest, message="Invalid evidence: " + str(exc)), {}


def _finding(code: str, category: Any, message: str, affects: list[str] | None = None,
             block: bool = False) -> Finding:
    return Finding(code=code, category=category, severity="error" if block else "warning", message=message,
                   affects=affects or [], blocks_in_enforce=block)


def gather() -> tuple[GovernanceStatus, dict[str, dict[str, Any]]]:
    controls, digest = policy()
    checked = today()
    findings: list[Finding] = []
    evidence: list[Evidence] = []
    payloads: dict[str, dict[str, Any]] = {}
    hashes: dict[str, str | None] = {}
    for name in EVIDENCE:
        record, payload = _evidence(name, hashes)
        evidence.append(record)
        payloads[name] = payload
        if record.status != "verified":
            findings.append(_finding("evidence_" + name + "_" + record.status, "integrity",
                                     name + ": " + record.message, DEPENDENCIES[name], bool(DEPENDENCIES[name])))
    metadata = payloads["classifier"]
    source_date = date.fromisoformat(metadata["as_of"]) if metadata else None
    age = (checked - source_date).days if source_date else None
    if age is not None and (age < 0 or age > controls.max_source_age_calendar_days):
        findings.append(_finding("source_stale" if age >= 0 else "source_future_dated", "freshness",
                                 f"Classifier snapshot {source_date} is {age} calendar days from server review date {checked}.",
                                 ["risk", "classify", "recommend", "counterfactual"], True))
    quality = payloads["quality"]
    if quality and not quality["return_universe_ready"]:
        findings.append(_finding("unresolved_data_review", "coverage", "The full return universe has unresolved reviewed data findings. Held-asset coverage is checked separately."))
    if metadata.get("experimental", True) or not metadata.get("production_approved", False):
        findings.append(_finding("experimental_model", "model_trust", "The classifier is experimental; production model selection and approval remain open.", ["classify", "counterfactual"]))
    if metadata.get("probability_calibration") != "calibrated":
        findings.append(_finding("uncalibrated_probabilities", "model_trust", "Classifier probabilities are uncalibrated relative forward-volatility tiers, not probabilities of portfolio loss.", ["classify", "counterfactual"]))
    validation = payloads["validation"]
    scores = []
    if validation:
        for row in validation["comparison"]:
            scores.append(ModelScore(model=row["model"], purged_macro_f1=row["macro_f1_mean"], fold_std=row["macro_f1_std"],
                                     holdout_macro_f1=validation["holdout"][row["model"]]["macro_f1"]))
        best = max(scores, key=lambda s: s.holdout_macro_f1)
        deployed = next((s for s in scores if s.model == "LightGBM"), None)
        if deployed and best.holdout_macro_f1 > deployed.holdout_macro_f1:
            findings.append(_finding("baseline_outperforms_prototype", "model_trust",
                                     f"{best.model} later-holdout macro-F1 {best.holdout_macro_f1:.3f} exceeds the LightGBM prototype's {deployed.holdout_macro_f1:.3f}.", ["classify", "counterfactual"]))
        findings.append(_finding("dependent_training_samples", "model_trust", "Synthetic portfolios share market episodes; row counts overstate independent evidence."))
    backtest = payloads["backtest"]
    episodes = backtest.get("episodes", [])
    observations = sum(e["observations"] for e in episodes) if backtest else None
    if backtest:
        findings.append(_finding("limited_backtest_evidence", "model_trust",
                                 f"Strategy evidence covers {len(episodes)} separate windows and {observations} test returns, with retrospective survivor selection and no untouched final strategy holdout."))
    findings.extend([_finding("static_sector_mapping", "coverage", "Sector exposures use the dated scenario map, including Reliance's simplified oil/gas assignment; historical look-through is not reconstructed."),
                     _finding("conditional_research_models", "model_trust", "Simulation distributions and filtered HMM regimes are conditional research diagnostics; they do not approve trades or establish strategy superiority.")])
    trust = ModelTrust(model_name=metadata.get("model_name"), version=metadata.get("version"),
                       experimental=metadata.get("experimental", True), production_approved=metadata.get("production_approved", False),
                       calibration=metadata.get("probability_calibration", "unavailable"),
                       training_start=metadata.get("training_feature_start"), training_end=metadata.get("training_feature_end"),
                       labels_through=metadata.get("label_data_through"), volatility_cutoffs=metadata.get("annualized_volatility_cutoffs", []),
                       distinct_training_dates=validation.get("distinct_dates"),
                       approximate_label_episodes=validation.get("approximate_nonoverlapping_label_episodes"), comparisons=scores,
                       backtest_windows=len(episodes) if backtest else None, backtest_observations=observations)
    assets = metadata.get("assets", [])
    return GovernanceStatus(checked_on=checked, policy=controls, policy_sha256=digest, source_as_of=source_date,
                            source_age_calendar_days=age, evidence=evidence, findings=findings, model_trust=trust,
                            data_checks=quality.get("checks", []), unresolved_data_findings=quality.get("unresolved", []),
                            example_positions_inr={a: 100000 for a in assets}, assumptions=[
        "Research controls are per-request diagnostics, not regulatory compliance, personal suitability or trade authorization.",
        "Advisory mode preserves analysis and reports findings. Enforce mode blocks affected calculations on required evidence/coverage failures and checks proposed allocations against the selected exposure limits.",
        "Current exposure breaches remain diagnosable. Strict optimizer caps can tighten asset/sector limits; HHI is independently checked on returned candidates.",
        "Age limits use Asia/Kolkata server dates and calendar days. Current source age and historical portfolio valuation dates are distinct.",
        "Optional dynamic-allocation and news extensions remain disabled. Core functions require no external API key.",
    ]), payloads


def exposure_review(weights: dict[str, float], selection: GovernanceSelection) -> tuple[list[ExposureCheck], dict[str, float], float]:
    controls, _ = policy()
    limits = controls.profiles[selection.profile]
    grouping = yaml.safe_load((ROOT / "config/scenarios.yaml").read_text(encoding="utf-8"))["holdings"]
    sectors: dict[str, float] = {}
    unknown = 0.0
    for ticker, weight in weights.items():
        mapping = grouping.get(ticker, {})
        coverage = sum(mapping.values())
        if not 0 <= coverage <= 1 + 1e-8:
            raise ValueError("Sector mapping fractions must sum to at most one.")
        unknown += weight * max(0, 1 - coverage)
        for sector, fraction in mapping.items():
            if not isfinite(fraction) or fraction < 0:
                raise ValueError("Sector mapping fractions must be nonnegative and finite.")
            sectors[sector] = sectors.get(sector, 0) + weight * fraction
    values = [("maximum_asset_weight", max(weights.values()), limits.max_asset),
              ("maximum_sector_weight", max(sectors.values(), default=0) if unknown < 1e-8 else None, limits.max_sector),
              ("hhi", sum(v * v for v in weights.values()), limits.max_hhi)]
    checks = [ExposureCheck(name=name, actual=actual, limit=limit,
                            passed=actual <= limit + 1e-8 if actual is not None else None) for name, actual, limit in values]
    return checks, sectors, unknown


@lru_cache(maxsize=4)
def _prices(raw: str) -> pd.DataFrame:
    panel = _json(raw)
    return pd.DataFrame(panel["values"], columns=panel["columns"], index=pd.to_datetime(panel["sessions"]), dtype=float)


def assess(weights: dict[str, float], as_of: date, selection: GovernanceSelection,
           capital: float | None = None, lookback: int = 252) -> GovernanceAssessment:
    status, data = gather()
    weights = {k: v for k, v in sorted(weights.items()) if v > 0}
    if not weights or not all(isfinite(v) and v >= 0 for v in weights.values()) or abs(sum(weights.values()) - 1) > 1e-8:
        raise ValueError("Governance requires normalized finite long-only weights.")
    checks, sectors, unknown = exposure_review(weights, selection)
    findings = list(status.findings)
    for check in checks:
        if check.passed is False:
            label = {"maximum_asset_weight": "Largest holding weight", "maximum_sector_weight": "Largest mapped sector weight", "hhi": "Concentration (HHI)"}[check.name]
            detail = f"{check.actual:.4f} exceeds {check.limit:.4f}" if check.name == "hhi" else f"{check.actual:.2%} exceeds {check.limit:.2%}"
            findings.append(_finding("limit_" + check.name, "exposure", label + ": " + detail + ".", ["recommend", "counterfactual"]))
    if unknown > 1e-8:
        findings.append(_finding("unmapped_sector_exposure", "coverage", f"Sector mapping is missing for {unknown:.2%} of capital.", OPERATIONS, True))
    metadata = data["classifier"]
    excluded = sorted(set(weights).difference(metadata.get("assets", [])))
    if excluded:
        findings.append(_finding("model_sleeve_uncovered", "coverage", "No verified classifier/current-risk coverage for: " + ", ".join(excluded), ["risk", "classify", "recommend", "counterfactual"], True))
    if metadata and as_of.isoformat() != metadata["as_of"]:
        findings.append(_finding("classifier_date_uncovered", "coverage", "The supplied valuation date differs from the classifier/current-risk snapshot.", ["risk", "classify", "recommend", "counterfactual"], True))
    if selection.require_production_model and not status.model_trust.production_approved:
        findings.append(_finding("production_model_required", "model_trust", "This request requires a production-approved model; the current classifier has no production approval.", ["classify", "counterfactual"], True))
    manifest_hash = text_sha256(ROOT / "data/manifest.json") if (ROOT / "data/manifest.json").exists() else None
    if selection.snapshot_id and selection.snapshot_id != manifest_hash:
        findings.append(_finding("portfolio_snapshot_stale", "integrity", "The applied portfolio references a different data-manifest snapshot. Review and apply it again.", OPERATIONS, True))
    findings.append(_finding("unverified_user_valuation", "valuation", "Portfolio amounts and quantity marks are supplied inputs; valuation prices and transaction history are not independently verified."))
    if as_of > status.checked_on:
        findings.append(_finding("future_portfolio_date", "freshness", "The portfolio valuation date is after the server review date.", OPERATIONS, True))
    if data["history"]:
        prices = _prices((ROOT / "artifacts/backtest/prices.json").read_text(encoding="utf-8"))
        history_age = (status.checked_on - prices.index[-1].date()).days
        if history_age < 0 or history_age > status.policy.max_source_age_calendar_days:
            findings.append(_finding("simulation_source_stale", "freshness", f"The latest historical simulation source is {history_age} calendar days from the server review date.", ["simulate"], True))
        missing = sorted(set(weights).difference(prices.columns))
        if missing:
            findings.append(_finding("historical_sleeve_uncovered", "coverage", "Verified historical prices exclude: " + ", ".join(missing), ["simulate", "replay"], True))
        else:
            history = prices.loc[:str(as_of), list(weights)].pct_change(fill_method=None).tail(lookback)
            if pd.Timestamp(as_of) not in prices.index or len(history) < lookback or history.isna().any().any():
                findings.append(_finding("estimation_window_incomplete", "coverage", f"A complete {lookback}-session held-asset estimation window is unavailable; missing dates remain missing.", ["risk", "classify", "recommend", "counterfactual", "simulate"], True))
            benchmark = prices.loc[:str(as_of), "^NSEI"].pct_change(fill_method=None).tail(252)
            if len(benchmark) < 252 or benchmark.isna().any():
                findings.append(_finding("benchmark_window_incomplete", "coverage", "The 252-session benchmark risk window is incomplete.", ["risk", "classify", "counterfactual"], True))
    turnover = data["turnover"]
    if turnover:
        turnover_age = (status.checked_on - date.fromisoformat(turnover["sessions"][-1])).days
        if turnover_age < 0 or turnover_age > status.policy.max_source_age_calendar_days:
            findings.append(_finding("turnover_source_stale", "freshness", f"Verified turnover is {turnover_age} calendar days from the server review date.", ["liquidity"], True))
        sessions = [s for s in turnover["sessions"] if s <= as_of.isoformat()]
        if len(sessions) < 20 or sessions[-1] != as_of.isoformat() or any(a not in turnover["histories_inr"] for a in weights):
            findings.append(_finding("liquidity_coverage_unknown", "coverage", "Twenty verified turnover sessions ending on the valuation date do not cover the entire portfolio.", ["liquidity"], True))
    blocked = {op for f in findings if f.blocks_in_enforce for op in f.affects}
    allowed = {op: selection.mode != "enforce" or op not in blocked for op in OPERATIONS}
    fingerprint = hashlib.sha256(json.dumps({"weights": weights, "as_of": str(as_of), "capital": capital,
                                             "snapshot_id": selection.snapshot_id}, sort_keys=True).encode()).hexdigest()
    assessment_id = hashlib.sha256(json.dumps({"portfolio": fingerprint, "policy": status.policy_sha256,
                                               "selection": selection.model_dump(mode="json"), "date": str(status.checked_on),
                                               "estimation_sessions": lookback, "checks": [c.model_dump() for c in checks],
                                               "findings": [f.model_dump() for f in findings], "operation_allowed": allowed,
                                               "evidence": [(e.name, e.sha256, e.status) for e in status.evidence]}, sort_keys=True).encode()).hexdigest()
    return GovernanceAssessment(checked_on=status.checked_on, as_of=as_of, mode=selection.mode, profile=selection.profile,
                                require_production_model=selection.require_production_model, policy_version=status.policy.version,
                                policy_sha256=status.policy_sha256, assessment_id=assessment_id, portfolio_fingerprint=fingerprint,
                                portfolio_value_inr=capital, weights=weights, sector_weights=sectors, unmapped_weight=unknown,
                                exposure_status="unknown" if unknown > 1e-8 else "breached" if any(c.passed is False for c in checks) else "within_limits",
                                exposure_checks=checks, findings=findings, operation_allowed=allowed,
                                status="blocked" if not all(allowed.values()) else "review_required", assumptions=status.assumptions)
