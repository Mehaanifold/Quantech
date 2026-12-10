import json

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from quantech.api import phase8
from quantech.api.main import app
from quantech.config import ROOT
from quantech.data.frozen import frozen_panel

client = TestClient(app)
POSITIONS = {"TCS.NS": 60000, "HDFCBANK.NS": 40000}


def test_real_simulations_reproduce_and_scale_capital_without_changing_probabilities():
    request = {"positions_inr": POSITIONS, "as_of": "2026-12-09", "paths": 300}
    response = client.post("/portfolio/simulate", json=request)
    assert response.status_code == 200, response.text
    data = response.json()
    assert data == client.post("/portfolio/simulate", json=request).json()
    scaled = client.post("/portfolio/simulate", json={**request, "positions_inr": {a: 2 * v for a, v in POSITIONS.items()}}).json()
    assert len(data["results"]) == 2
    for first, doubled in zip(data["results"], scaled["results"], strict=True):
        assert first["fit_end"] == request["as_of"]
        assert first["fit_sessions"] == 252
        assert first["terminal_cvar_95"] >= first["terminal_var_95"]
        assert first["probability_loss"] == doubled["probability_loss"]
        assert doubled["terminal_cvar_inr"] == pytest.approx(2 * first["terminal_cvar_inr"])
        assert first["fan"][0]["median"] == sum(POSITIONS.values())
        assert len(first["fan"]) == request.get("horizon", 20) + 1
        for point in first["fan"]:
            assert 0 < point["p05"] <= point["median"] <= point["p95"]


@pytest.mark.parametrize("extra", [{"horizon": 252, "paths": 5000}, {"paths": True}, {"seed": -1},
                                  {"target_return": "NaN"}, {"drift": "guaranteed"}, {"lookback": 59},
                                  {"as_of": "2026-12-10"}, {"as_of": "2010-02-01"},
                                  {"positions_inr": {"LIQUIDBEES.NS": 100}},
                                  {"positions_inr": {"TCS.NS": 1e308}}])
def test_simulation_rejects_invalid_or_uncovered_inputs(extra):
    result = client.post("/portfolio/simulate", json={"positions_inr": POSITIONS, "as_of": "2026-12-09", **extra})
    assert result.status_code == 422, result.text


def test_historical_as_of_simulation_cannot_see_future_price_perturbations(monkeypatch):
    prices, digest = frozen_panel()
    cutoff = pd.Timestamp("2022-11-30")
    body = {"positions_inr": POSITIONS, "as_of": str(cutoff.date()), "paths": 300}
    baseline = client.post("/portfolio/simulate", json=body)
    assert baseline.status_code == 200, baseline.text
    altered = prices.copy()
    altered.loc[altered.index > cutoff] *= 100
    monkeypatch.setattr(phase8, "_panel", lambda: (altered, digest))
    assert client.post("/portfolio/simulate", json=body).json() == baseline.json()


def test_simulation_rejects_a_gap_in_an_active_holding_without_filling(monkeypatch):
    prices, digest = frozen_panel()
    altered = prices.copy()
    altered.loc[altered.index[-5], "TCS.NS"] = np.nan
    monkeypatch.setattr(phase8, "_panel", lambda: (altered, digest))
    response = client.post("/portfolio/simulate", json={"positions_inr": POSITIONS, "as_of": "2026-12-09"})
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "simulation_history"


def test_real_replay_matches_independent_endpoint_ratios_and_rejects_uncovered_events():
    response = client.post("/portfolio/replay", json={"positions_inr": POSITIONS, "as_of": "2026-12-09", "event_id": "covid_crash_2020"})
    assert response.status_code == 200
    data = response.json()
    prices, _ = frozen_panel()
    expected = {a: value * (prices.loc["2020-03-23", a] / prices.loc["2020-02-19", a] - 1) for a, value in POSITIONS.items()}
    assert data["holding_pnl_inr"] == pytest.approx(expected)
    assert data["pnl_inr"] == pytest.approx(sum(expected.values()))
    assert data["post_value_inr"] == pytest.approx(sum(data["repriced_positions_inr"].values()))
    assert data["path"][0]["growth"] == 100
    for extra in ({"event_id": "financial_crisis_2008"}, {"as_of": "2019-12-31"},
                  {"positions_inr": {"TCS.NS": 60, "LIQUIDBEES.NS": 40}}):
        result = client.post("/portfolio/replay", json={"positions_inr": POSITIONS, "as_of": "2026-12-09", "event_id": "covid_crash_2020", **extra})
        assert result.status_code == 200
        assert result.json()["status"] == "unavailable"
        assert result.json()["portfolio_return"] is None
        assert result.json()["holding_pnl_inr"] == {}
    assert client.post("/portfolio/replay", json={"positions_inr": POSITIONS, "as_of": "2026-12-09", "event_id": "made_up"}).status_code == 422


def test_regime_training_precedes_predictions_and_historical_queries_have_no_future_points():
    result = client.get("/market/regimes")
    assert result.status_code == 200, result.text
    data = result.json()
    fits = {f["id"]: f for f in data["fits"]}
    assert len(data["points"]) == 126
    assert data["points"][-1]["date"] == data["as_of"]
    for point in data["points"]:
        fit = fits[point["fit_id"]]
        assert fit["train_end"] < fit["signal_start"] <= point["date"]
        if point["probabilities"] is not None:
            assert sum(point["probabilities"].values()) == pytest.approx(1)
            assert np.isfinite(list(point["probabilities"].values())).all()
    date = data["points"][60]["date"]
    historical = client.get("/market/regimes", params={"as_of": date}).json()
    assert all(p["date"] <= date for p in historical["points"])
    assert historical["points"][-1] == data["points"][60]
    assert client.get("/market/regimes?as_of=2008-01-01").status_code == 422


def test_regime_artifact_missing_invalid_and_stale_states(tmp_path, monkeypatch):
    monkeypatch.setattr(phase8, "ROOT", tmp_path)
    assert client.get("/market/regimes").status_code == 503
    folder = tmp_path / "artifacts/phase8"
    folder.mkdir(parents=True)
    path = folder / "regimes.json"
    path.write_text("{broken", encoding="utf-8")
    assert client.get("/market/regimes").json()["detail"]["code"] == "regimes_invalid"
    original = json.loads((ROOT / "artifacts/phase8/regimes.json").read_text(encoding="utf-8"))
    original["input_hashes"] = {"missing.yaml": "invalid"}
    path.write_text(json.dumps(original), encoding="utf-8")
    assert client.get("/market/regimes").status_code == 409


def test_research_options_contract():
    assert client.get("/research/options").json() == json.loads((ROOT / "contracts/research_options.json").read_text(encoding="utf-8"))
