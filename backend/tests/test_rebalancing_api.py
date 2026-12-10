import json

import pytest
from fastapi.testclient import TestClient

from quantech.api.main import app
from quantech.config import ROOT

client = TestClient(app)


def fixture(name):
    return json.loads((ROOT / "contracts" / f"{name}.json").read_text())


def test_allocation_methods_verify_constraints_and_expose_infeasibility():
    request = fixture("recommend_request")
    response = client.post("/portfolio/recommend", json=request)
    assert response.status_code == 200
    result = response.json()
    assert len(result["allocations"]) == 3
    for row in result["allocations"]:
        assert row["weights"] is not None
        assert sum(row["weights"].values()) == pytest.approx(1)
        assert max(row["weights"].values()) <= 0.35 + 1e-7
        assert row["metrics"]["estimated_volatility"] <= 0.18 + 1e-7
        assert row["turnover"] <= 0.3 + 1e-7
        assert row["cost_inr"] == pytest.approx(row["turnover"] * request["portfolio_value_inr"] * 0.0015)
    failed = client.post("/portfolio/recommend", json={**request, "max_asset": 0.01}).json()
    assert all(row["weights"] is None for row in failed["allocations"])


def test_counterfactual_independent_rescore_costs_and_fixed_market_state():
    request = fixture("counterfactual_request")
    response = client.post("/portfolio/counterfactual", json=request)
    assert response.status_code == 200
    result = response.json()
    assert result["found"], result["narrative"]
    independently_scored = client.post("/portfolio/classify", json={"weights": result["new_weights"]}).json()
    assert independently_scored["tier"] == result["after"]["tier"]
    assert independently_scored["probabilities"] == pytest.approx(result["after"]["probabilities"])
    assert result["after"]["tier"] == "Low"
    assert result["after"]["probabilities"]["Low"] >= 0.55
    assert result["after"]["features"]["vix"] == result["before"]["features"]["vix"]
    assert result["after"]["features"]["vix_change_20"] == result["before"]["features"]["vix_change_20"]
    moved = sum(abs(result["new_weights"].get(a, 0) - w) for a, w in request["weights"].items()) / 2
    assert result["turnover"] == pytest.approx(moved)
    assert moved <= request["max_turnover"]
    assert result["cost_inr"] == pytest.approx(moved * request["portfolio_value_inr"] * request["cost_bps"] / 10000)
    assert sum(t["amount_inr"] for t in result["net_trades"]) == pytest.approx(0, abs=1e-7)
    assert result["constraints_satisfied"]


def test_locks_zero_budget_and_already_target():
    weights = fixture("recommend_request")["weights"]
    result = client.post("/portfolio/counterfactual", json={
        "weights": weights, "target_tier": "Medium", "max_turnover": 0,
        "locked_assets": list(weights),
    }).json()
    assert result["found"]
    assert result["net_trades"] == []
    assert result["turnover"] == 0
    impossible = client.post("/portfolio/counterfactual", json={
        "weights": weights, "target_tier": "Low", "max_turnover": 0,
        "locked_assets": list(weights),
    }).json()
    assert not impossible["found"]
    assert impossible["new_weights"] == weights
    assert impossible["failure_reason"]


def test_locked_asset_stays_fixed_and_repeated_search_is_deterministic():
    request = {**fixture("counterfactual_request"), "locked_assets": ["TCS.NS"]}
    first = client.post("/portfolio/counterfactual", json=request).json()
    second = client.post("/portfolio/counterfactual", json=request).json()
    assert not first["timed_out"] and not second["timed_out"]
    assert first["new_weights"] == second["new_weights"]
    assert first["new_weights"]["TCS.NS"] == pytest.approx(request["weights"]["TCS.NS"])


@pytest.mark.parametrize("change", [
    {"max_turnover": 1.1}, {"max_asset": 0}, {"locked_assets": ["UNKNOWN"]},
    {"weights": {"UNKNOWN": 1}}, {"as_of": "2020-01-01"},
])
def test_invalid_rebalancing_inputs(change):
    request = fixture("recommend_request")
    assert client.post("/portfolio/recommend", json={**request, **change}).status_code == 422
