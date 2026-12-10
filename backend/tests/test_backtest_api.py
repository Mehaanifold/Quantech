import json

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from quantech.api import backtest
from quantech.api.main import app
from quantech.config import ROOT
from quantech.risk.metrics import risk_metrics


@pytest.fixture(scope="module")
def report():
    response = TestClient(app).get("/backtest/report")
    assert response.status_code == 200, response.text
    return response.json()


def test_real_artifact_contract_and_reconciliation(report):
    expected = json.loads((ROOT / "artifacts/backtest/report.json").read_text(encoding="utf-8"))
    assert report == expected
    assert len(report["episodes"]) == 3
    assert sum(e["observations"] for e in report["episodes"]) == 227
    for episode in report["episodes"]:
        calendars = [[p["date"] for p in r["path"]] for r in episode["results"]]
        assert all(dates == calendars[0] for dates in calendars)
        for result in episode["results"]:
            path = result["path"]
            assert path[0]["growth"] == 100
            values = pd.Series([p["net_return"] for p in path[1:]])
            assert result["metrics"] == pytest.approx(risk_metrics(values), rel=1e-10, abs=1e-12)
            assert np.prod(1 + values) * 100 == pytest.approx(path[-1]["growth"])
            assert sum(p["cost_inr"] for p in path) == pytest.approx(result["total_cost_inr"])
            assert sum(p["turnover"] for p in path) == pytest.approx(result["total_turnover"])
            for event in result["events"]:
                assert event["signal_date"] < event["execution_date"]
                position = calendars[0].index(event["signal_date"])
                assert event["execution_date"] == calendars[0][position + 1]
                if result["strategy"] == "counterfactual":
                    details = event["details"]
                    assert details["label_data_through"] < details["embargo_cutoff"] < event["signal_date"]
                    assert details["training_feature_end"] < details["label_data_through"]
                    assert details["covariance_end"] == event["signal_date"]
                if event["turnover"] > 0:
                    assert event["turnover"] <= report["config"]["max_turnover"] + 1e-7
            assert all(sum(p["weights"]) == pytest.approx(1) for p in path)
        baseline = episode["results"][0]
        assert baseline["intervals_95"]["annualized_return_minus_original"] == [0, 0]


def test_final_model_is_not_a_backtest_dependency(report):
    assert "artifacts/classifier/model.txt" not in report["input_hashes"]
    assert all("surviv" in a.lower() for a in report["assumptions"] if "sector groups" in a)


def test_missing_invalid_and_stale_artifact_states(tmp_path, monkeypatch):
    monkeypatch.setattr(backtest, "ROOT", tmp_path)
    client = TestClient(app)
    assert client.get("/backtest/report").status_code == 503
    folder = tmp_path / "artifacts/backtest"
    folder.mkdir(parents=True)
    path = folder / "report.json"
    path.write_text("{broken")
    assert client.get("/backtest/report").json()["detail"]["code"] == "backtest_invalid"
    original = json.loads((ROOT / "artifacts/backtest/report.json").read_text(encoding="utf-8"))
    original["input_hashes"] = {"config/missing.yaml": "different"}
    path.write_text(json.dumps(original), encoding="utf-8")
    response = client.get("/backtest/report")
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "backtest_stale"
