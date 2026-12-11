"""Probability quality, temporal isolation and prospective-test leakage controls."""

import copy
import json
from datetime import datetime, timezone

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from scipy.special import softmax

from quantech.api.main import app
from quantech.config import ROOT
from quantech.fingerprints import text_sha256
from quantech.ml.calibration import apply_calibration, portable_raw
from quantech.ml.calibration_research import calibration_split, fit_calibrator, probability_metrics
from quantech.validation.prospective import evaluate, verify_capture


def test_temperature_recovers_controlled_overconfidence_on_independent_data():
    rng = np.random.default_rng(21)
    logits = rng.normal(size=(12000, 3))
    truth = np.array([rng.choice(3, p=row) for row in softmax(logits, axis=1)])
    dates = np.repeat(pd.date_range("2020-01-01", periods=120), 100)
    parameters = fit_calibrator(3 * logits[:8000], truth[:8000], dates[:8000], "temperature")
    assert parameters["temperature"] == pytest.approx(3, abs=0.25)
    before = probability_metrics(truth[8000:], softmax(3 * logits[8000:], axis=1), dates[8000:])
    probabilities = apply_calibration(3 * logits[8000:], parameters)
    after = probability_metrics(truth[8000:], probabilities, dates[8000:])
    assert after["date_weighted_log_loss"] < before["date_weighted_log_loss"] - 0.1
    np.testing.assert_allclose(probabilities.sum(axis=1), 1)
    np.testing.assert_array_equal(probabilities.argmax(axis=1), logits[8000:].argmax(axis=1))


def test_weighting_does_not_turn_duplicate_portfolios_into_new_market_dates():
    truth = np.array([0, 1, 2])
    probabilities = np.array([[0.8, 0.1, 0.1], [0.1, 0.8, 0.1], [0.8, 0.1, 0.1]])
    dates = np.array(["2020-01-01", "2020-01-02", "2020-01-03"])
    original = probability_metrics(truth, probabilities, dates)
    indices = np.array([0] * 40 + [1, 2])
    repeated = probability_metrics(truth[indices], probabilities[indices], dates[indices])
    assert original["date_weighted_log_loss"] == pytest.approx(repeated["date_weighted_log_loss"])
    assert original["date_weighted_brier"] == pytest.approx(repeated["date_weighted_brier"])


def test_calibration_split_purges_labels_and_keeps_date_groups():
    calendar = pd.bdate_range("2010-01-01", periods=300)
    data = pd.DataFrame({"date": np.repeat(calendar[:260], 3), "label_end": np.repeat(calendar[20:280], 3)})
    fit, calibration = calibration_split(data, calendar)
    boundary = calendar.get_loc(calibration.date.min())
    assert calendar.get_indexer(fit.label_end).max() < boundary - 20
    assert not set(fit.date).intersection(calibration.date)
    assert calibration.groupby("date").size().eq(3).all()
    changed = data.copy()
    changed["fwd_vol"] = 999
    fit_changed, cal_changed = calibration_split(changed, calendar)
    assert fit.index.equals(fit_changed.index) and calibration.index.equals(cal_changed.index)


@pytest.mark.parametrize("parameters", [
    {"temperature": 0, "bias": [0, 0, 0]}, {"temperature": 1, "bias": [0, float("nan"), 0]},
    {"temperature": float("nan"), "bias": [0, 0, 0]},
])
def test_invalid_calibration_rejected(parameters):
    with pytest.raises(ValueError):
        apply_calibration(np.zeros((2, 3)), parameters)


def test_calibrator_requires_all_classes():
    with pytest.raises(ValueError, match="all three classes"):
        fit_calibrator(np.zeros((4, 3)), np.array([0, 0, 1, 1]), pd.date_range("2020-01-01", periods=4), "temperature")


def test_prospective_capture_rejects_reused_or_post_outcome_predictions():
    protocol = {"model_sha256": "a" * 64, "feature_dates_after": "2026-12-11"}
    capture = {"as_of": "2027-01-04", "captured_at_utc": "2027-01-04T12:00:00+00:00", "model_sha256": "a" * 64, "protocol_sha256": "b" * 64}
    verify_capture(capture, "2027-01-04", "2027-02-01", protocol, "b" * 64, datetime(2027, 1, 4, 12, 1, tzinfo=timezone.utc))
    for change, day, committed in [
        ({"as_of": "2026-12-09", "captured_at_utc": "2026-12-09T12:00:00+00:00"}, "2026-12-09", datetime(2026, 12, 9, 12, 1, tzinfo=timezone.utc)),
        ({}, "2027-01-04", datetime(2027, 2, 1, 12, tzinfo=timezone.utc)),
        ({}, "2027-01-04", datetime(2027, 1, 5, 12, tzinfo=timezone.utc)),
        ({"model_sha256": "changed"}, "2027-01-04", datetime(2027, 1, 4, 12, 1, tzinfo=timezone.utc)),
        ({"protocol_sha256": "changed"}, "2027-01-04", datetime(2027, 1, 4, 12, 1, tzinfo=timezone.utc)),
    ]:
        with pytest.raises(ValueError):
            verify_capture({**capture, **change}, day, "2027-02-01", protocol, "b" * 64, committed)


def test_frozen_history_cannot_produce_an_untouched_final_score():
    result = evaluate(ROOT / "artifacts/calibration", ROOT / "artifacts/backtest/prices.json")
    assert result["status"] == "pending_new_prospective_labels"
    assert result["score"] is None and not result["untouched"]
    assert result["observed_feature_sessions"] == result["mature_feature_sessions"] == 0


def test_candidate_api_probabilities_are_portable_and_governance_blocks_approval():
    client = TestClient(app)
    status = client.get("/model/calibration")
    assert status.status_code == 200
    data = status.json()
    assert data["selection"]["model"] == "Logistic regression"
    assert not data["production_approved"]
    legacy = json.loads((ROOT / "artifacts/classifier/metadata.json").read_text())
    request = {"weights": legacy["example_weights"]}
    response = client.post("/portfolio/classify-calibrated", json=request)
    assert response.status_code == 200
    result = response.json()
    model = json.loads((ROOT / "artifacts/calibration/model.json").read_text())
    features = pd.DataFrame([result["features"]])[model["features"]]
    expected = apply_calibration(portable_raw(model["model"], features), model["calibration"])[0]
    assert list(result["probabilities"].values()) == pytest.approx(expected)
    assert sum(result["probabilities"].values()) == pytest.approx(1)
    blocked = client.post("/portfolio/classify-calibrated", json=request, headers={
        "X-Quantech-Governance-Mode": "enforce", "X-Quantech-Require-Production-Model": "true"})
    assert blocked.status_code == 409
    assert client.post("/portfolio/classify-calibrated", json={"weights": {"UNKNOWN": 1}}).status_code == 422


def test_report_temporal_boundaries_and_frozen_selection():
    report = json.loads((ROOT / "artifacts/calibration/report.json").read_text())
    for row in report["folds"]:
        assert row["fit"]["labels_through"] < row["calibration"]["feature_start"]
        assert row["calibration"]["labels_through"] < row["test"]["feature_start"]
    assert report["selection"] == min(report["comparison"], key=lambda r: r["date_weighted_log_loss"])
    protocol = json.loads((ROOT / "artifacts/calibration/protocol.json").read_text())
    assert protocol["model_sha256"] == text_sha256(ROOT / "artifacts/calibration/model.json")
    assert protocol["feature_dates_after"] >= report["frozen_candidate"]["as_of"]
    assert report["retrospective_audit"]["status"] == "reused_retrospective_audit_not_untouched"
    assert report["final_evaluation"]["score"] is None


def test_candidate_evidence_tamper_fails_closed(tmp_path, monkeypatch):
    import shutil
    from quantech.api import calibration

    folder = tmp_path / "artifacts/calibration"
    shutil.copytree(ROOT / "artifacts/calibration", folder)
    model = json.loads((folder / "model.json").read_text())
    protocol = json.loads((folder / "protocol.json").read_text())
    for relative in {**model["input_hashes"], **protocol["input_hashes"]}:
        destination = tmp_path / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / relative, destination)
    monkeypatch.setattr(calibration, "ROOT", tmp_path)
    assert TestClient(app).get("/model/calibration").status_code == 200
    broken = copy.deepcopy(model)
    broken["calibration"]["temperature"] *= 2
    (folder / "model.json").write_text(json.dumps(broken))
    assert TestClient(app).get("/model/calibration").status_code == 503


def test_final_engine_scores_only_a_complete_pre_outcome_ledger(tmp_path, monkeypatch):
    """Synthetic future prices and mocked Git transport exercise the completion branch."""
    import subprocess
    from quantech.validation import prospective as module

    model = json.loads((ROOT / "artifacts/calibration/model.json").read_text())
    protocol = json.loads((ROOT / "artifacts/calibration/protocol.json").read_text())
    protocol["required_feature_sessions"] = 3  # Small isolated test fixture, never a release protocol.
    protocol["portfolio_count"] = 5
    from quantech.ml.dataset import generate_portfolios
    portfolios = generate_portfolios(model["assets"], 5, protocol["portfolio_seed"])
    protocol["portfolios_sha256"] = module.json_hash(portfolios)
    original = module.read_panel(ROOT / "artifacts/backtest/prices.json")
    future_dates = pd.bdate_range(original.index[-1] + pd.Timedelta(days=1), periods=180)
    rng = np.random.default_rng(123)
    future = pd.DataFrame(original.iloc[-1].to_numpy() * np.exp(np.cumsum(rng.normal(0, 0.01, size=(180, len(original.columns))), axis=0)),
                          index=future_dates, columns=original.columns)
    panel = pd.concat([original, future])
    folder = tmp_path / "artifacts/calibration"
    (folder / "predictions").mkdir(parents=True)
    (folder / "protocol.json").write_text(json.dumps(protocol))
    panel_path = tmp_path / "panel.json"
    panel_path.write_text("synthetic fixture only")
    dates = module.prospective_dates(panel, protocol)[:3]
    for day in dates:
        capture = {"as_of": str(day.date()), "captured_at_utc": str(day.date()) + "T12:00:00+00:00",
                   "model_sha256": protocol["model_sha256"], "protocol_sha256": text_sha256(folder / "protocol.json"),
                   "predictions": module.predict_date(panel, day, model, portfolios)}
        (folder / "predictions" / (str(day.date()) + ".json")).write_text(json.dumps(capture))
    monkeypatch.setattr(module, "ROOT", tmp_path)
    monkeypatch.setattr(module, "verify_protocol", lambda _: (protocol, model))
    monkeypatch.setattr(module, "reviewed_panel", lambda *_: panel)

    def git_output(args, **_kwargs):
        if args[1] == "show":
            file = tmp_path / args[2].removeprefix("HEAD:")
            if not file.exists():
                raise subprocess.CalledProcessError(1, args)
            return file.read_bytes()
        day = (tmp_path / args[-1]).stem
        return (day + "T12:01:00+00:00").encode()

    monkeypatch.setattr(module.subprocess, "check_output", git_output)
    result = module.evaluate(folder, panel_path)
    assert result["status"] == "completed_prospective" and result["untouched"]
    assert result["rows"] == 15 and len(result["captures"]) == 3
    assert np.isfinite(result["score"]["date_weighted_log_loss"])
    assert "persistence" in result and "paired_uncertainty" in result
    (folder / "predictions" / (str(dates[0].date()) + ".json")).unlink()
    with pytest.raises(ValueError, match="Missing pre-outcome committed capture"):
        module.evaluate(folder, panel_path)
