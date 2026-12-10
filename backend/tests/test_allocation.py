import numpy as np
import pandas as pd
import pytest
from hypothesis import given, settings, strategies as st

from quantech.allocation.optimizers import Constraints, feasible, hrp_weights, optimize, shrunk_covariance
from quantech.counterfactual.search import find_counterfactual, turnover
from quantech.ml.features import FeatureEngine, MODEL_FEATURES


def test_hrp_inverse_variance_on_two_uncorrelated_assets():
    weights = hrp_weights(np.diag([1.0, 4.0]))
    assert weights == pytest.approx([0.8, 0.2])


def test_minimum_variance_hand_solution_and_caps():
    covariance = np.diag([1.0, 4.0])
    sectors = np.eye(2)
    weights, _ = optimize(covariance, sectors, Constraints(1, 1))
    assert weights == pytest.approx([0.8, 0.2], abs=1e-5)
    capped, _ = optimize(covariance, sectors, Constraints(0.6, 1))
    assert capped == pytest.approx([0.6, 0.4], abs=1e-5)
    assert optimize(covariance, sectors, Constraints(0.4, 1))[0] is None


@settings(max_examples=10, deadline=None)
@given(seed=st.integers(0, 1000))
def test_allocations_respect_caps_locks_and_turnover(seed):
    rng = np.random.default_rng(seed)
    returns = pd.DataFrame(rng.normal(0, 0.01, (252, 5)))
    covariance = shrunk_covariance(returns)
    original = np.full(5, 0.2)
    sectors = np.array([[1, 1, 0, 0, 0], [0, 0, 1, 1, 0], [0, 0, 0, 0, 1]])
    limits = Constraints(0.35, 0.5, 0.2)
    for method in ("hrp", "minimum_variance", "equal_weight"):
        weights, _ = optimize(covariance, sectors, limits, method, original, (0,), 0.1)
        assert weights is not None
        assert feasible(weights, covariance, sectors, limits, original, (0,), 0.1)
        assert weights[0] == pytest.approx(original[0], abs=1e-7)


def test_covariance_rejects_gaps_and_is_positive_definite():
    rng = np.random.default_rng(10)
    returns = pd.DataFrame(rng.normal(size=(70, 3)))
    covariance = shrunk_covariance(returns)
    assert np.linalg.eigvalsh(covariance).min() > 0
    returns.iloc[0, 0] = np.nan
    with pytest.raises(ValueError):
        shrunk_covariance(returns)


def test_search_supports_more_than_twenty_transfers_and_locked_assets():
    def predictor(matrix):
        low = np.where(matrix[:, 1] >= 0.25 - 1e-10, 0.9,
                       0.1 + 0.008 * np.round(matrix[:, 1] * 100))
        return np.column_stack([low, np.zeros(len(low)), 1 - low])
    original = np.array([1.0, 0.0, 0.0])
    covariance = np.diag([1e-6, 0.5e-6, 4e-6])
    result = find_counterfactual(original, predictor, covariance, np.eye(3), Constraints(1, 1),
                                 target=0, max_turnover=0.3, time_budget=30, top_k=3)
    assert result["found"]
    assert result["depth_reached"] >= 25
    assert turnover(result["weights"], original) == pytest.approx(0.25)
    locked = find_counterfactual(original, predictor, covariance, np.eye(3), Constraints(1, 1),
                                 target=0, locked=(0,), max_turnover=0.3)
    assert not locked["found"]
    assert np.array_equal(locked["weights"], original)


def test_search_matches_exhaustive_tiny_grid_and_already_target():
    def predictor(matrix):
        low = np.where(matrix[:, 1] >= 0.2 - 1e-10, 0.9, 0.1)
        return np.column_stack([low, np.zeros(len(low)), 1 - low])
    original = np.array([1.0, 0.0, 0.0])
    covariance = np.diag([1e-6, 0.5e-6, 4e-6])
    result = find_counterfactual(original, predictor, covariance, np.eye(3), Constraints(1, 1),
                                 target=0, step=0.1, max_turnover=0.3, top_k=3)
    exhaustive = [np.array([a, b, 10 - a - b]) / 10
                  for a in range(11) for b in range(11 - a)]
    minimum = min(turnover(w, original) for w in exhaustive if predictor(w[None, :])[0, 0] >= 0.55)
    assert turnover(result["weights"], original) == pytest.approx(minimum)
    already = find_counterfactual(result["weights"], predictor, covariance, np.eye(3), Constraints(1, 1),
                                  target=0)
    assert already["found"]
    assert turnover(already["weights"], result["weights"]) == 0


def test_batched_features_match_shared_full_history_formulas():
    rng = np.random.default_rng(45)
    dates = pd.bdate_range("2020-01-01", periods=350)
    returns = pd.DataFrame(rng.normal(0, 0.01, (350, 4)), index=dates, columns=list("ABCD"))
    engine = FeatureEngine(returns, returns.mean(axis=1), pd.Series(rng.uniform(10, 40, 350), index=dates))
    weights = rng.dirichlet(np.ones(4), size=20)
    batch = engine.compute_latest_features_batch(weights)
    for index, vector in enumerate(weights):
        full = engine.compute_features(dict(zip(list("ABCD"), vector, strict=True)))
        assert batch.loc[index, MODEL_FEATURES].to_numpy() == pytest.approx(
            full[MODEL_FEATURES].iloc[-1].to_numpy(), abs=1e-10)
