import json
import shutil

import pytest
from fastapi.testclient import TestClient

from quantech.api import tools
from quantech.api.main import app
from quantech.config import ROOT

client = TestClient(app)


def fixture(name):
    return json.loads((ROOT / "contracts" / f"{name}.json").read_text())


def test_metadata_and_real_data_contracts():
    assert client.get("/portfolio/tools").json() == fixture("tools")
    for route, name in (("/portfolio/liquidity", "liquidity"), ("/stress/sectors", "stress")):
        response = client.post(route, json=fixture(name + "_request"))
        assert response.status_code == 200
        assert response.json() == fixture(name)


def test_liquidity_reconciles_and_volume_drought_reduces_capacity():
    request = fixture("liquidity_request")
    request["positions_inr"] = {t: p * 10000 for t, p in request["positions_inr"].items()}
    base = client.post("/portfolio/liquidity", json=request).json()
    drought = client.post("/portfolio/liquidity", json={**request, "volume_multiplier": 0.5}).json()
    assert base["coverage_fraction"] == 1
    assert drought["estimated_sellable_inr"] < base["estimated_sellable_inr"]
    assert drought["portfolio_value_inr"] == pytest.approx(
        drought["estimated_sellable_inr"] + drought["known_unsold_inr"] + drought["unknown_inr"])
    for ticker in base["holdings"]:
        assert drought["holdings"][ticker]["daily_capacity_inr"] == pytest.approx(
            base["holdings"][ticker]["daily_capacity_inr"] * 0.5)
        assert drought["holdings"][ticker]["days_to_exit"] >= base["holdings"][ticker]["days_to_exit"]


def test_uncovered_date_reports_unknown():
    request = {**fixture("liquidity_request"), "as_of": "2026-12-10"}
    response = client.post("/portfolio/liquidity", json=request)
    assert response.status_code == 200
    result = response.json()
    assert result["coverage_fraction"] == 0
    assert result["unknown_inr"] == result["portfolio_value_inr"]
    assert result["estimated_sellable_inr"] == 0
    assert all(row["status"] == "unknown" and row["reason"] for row in result["holdings"].values())


def test_sector_crash_has_independently_calculated_attribution():
    request = fixture("stress_request")
    result = client.post("/stress/sectors", json=request).json()
    assert result["mapped_pnl_inr"] == -235000
    assert result["post_shock_value_inr"] == 765000
    assert result["portfolio_return"] == -0.235
    assert sum(result["holding_pnl_inr"].values()) == result["mapped_pnl_inr"]
    assert sum(result["sector_pnl_inr"].values()) == result["mapped_pnl_inr"]
    assert sum(result["sector_exposure_inr"].values()) == 1000000


def test_partial_mapping_returns_subtotal_and_null_portfolio_estimate(monkeypatch):
    config = tools._config()
    del config["holdings"]["HDFCBANK.NS"]
    monkeypatch.setattr(tools, "_config", lambda: config)
    result = client.post("/stress/sectors", json=fixture("stress_request")).json()
    assert result["unknown_inr"] == 300000
    assert result["mapped_pnl_inr"] == -145000
    assert result["post_shock_value_inr"] is None
    assert result["portfolio_return"] is None


@pytest.mark.parametrize("changes", [
    {"positions_inr": {"HDFCBANK.NS": -1}}, {"positions_inr": {"HDFCBANK.NS": 0}},
    {"positions_inr": {"^NSEI": 100}}, {"positions_inr": {"UNKNOWN": 100}},
    {"participation": 0}, {"volume_multiplier": 1.1}, {"horizon_days": 2.5},
    {"positions_inr": {"HDFCBANK.NS": 1e308, "TCS.NS": 1e308}},
])
def test_liquidity_rejects_invalid_requests(changes):
    assert client.post("/portfolio/liquidity", json={**fixture("liquidity_request"), **changes}).status_code == 422


@pytest.mark.parametrize("shocks", [{"unknown": -0.3}, {"it": -1.01}, {"it": 0.1}, {}])
def test_sector_crash_rejects_invalid_shocks(shocks):
    assert client.post("/stress/sectors", json={**fixture("stress_request"), "shocks": shocks}).status_code == 422


def test_offline_artifact_zero_capacity_and_stale_inputs(tmp_path, monkeypatch):
    for name in ("artifacts/turnover.json", "config/scenarios.yaml", "config/universe.yaml",
                 "data/manifest.json", "data/reference_manifest.json"):
        target = tmp_path / name
        target.parent.mkdir(exist_ok=True, parents=True)
        shutil.copy(ROOT / name, target)
    monkeypatch.setattr(tools, "ROOT", tmp_path)
    # No raw market cache or official reference files are present.
    path = tmp_path / "artifacts/turnover.json"
    data = json.loads(path.read_text())
    data["histories_inr"]["HDFCBANK.NS"] = [0] * 20
    path.write_text(json.dumps(data))
    request = {**fixture("liquidity_request"), "positions_inr": {"HDFCBANK.NS": 100}}
    response = client.post("/portfolio/liquidity", json=request)
    assert response.status_code == 200
    assert response.json()["holdings"]["HDFCBANK.NS"]["status"] == "zero_capacity"
    assert response.json()["known_unsold_inr"] == 100
    (tmp_path / "data/manifest.json").write_text("{}")
    assert client.post("/portfolio/liquidity", json=request).status_code == 409
    path.write_text("invalid json")
    assert client.post("/portfolio/liquidity", json=request).status_code == 503
    path.unlink()
    assert client.get("/portfolio/tools").status_code == 503


def test_browser_origin_can_post():
    response = client.options("/portfolio/liquidity", headers={
        "Origin": "http://localhost:5173", "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "content-type",
    })
    assert response.status_code == 200
    assert "POST" in response.headers["access-control-allow-methods"]


@pytest.mark.parametrize("value", ["NaN", "Infinity", "-Infinity"])
def test_nonfinite_json_input_returns_serializable_validation_error(value):
    response = client.post("/portfolio/liquidity",
                           content='{"positions_inr":{"TCS.NS":' + value + '},"as_of":"2026-12-08"}',
                           headers={"content-type": "application/json"})
    assert response.status_code == 422
    assert response.json()["detail"][0]["type"] == "finite_number"
