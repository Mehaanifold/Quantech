import numpy as np
import pandas as pd
import pytest
from statistics import NormalDist

from quantech.regimes.hmm import GaussianHMM, _expectations, fit_hmm
from quantech.regimes.service import build_regimes, rule_state
from quantech.simulation.engine import simulate, terminal_tail
from quantech.stress.replay import replay


def frame(values):
    return pd.DataFrame(values, index=pd.bdate_range("2020-01-01", periods=len(values)))


def test_gaussian_quantile_matches_known_one_asset_distribution_and_seed():
    rng = np.random.default_rng(11)
    logs = rng.normal(0, .02, (1000, 1))
    data = frame(np.expm1(logs))
    result = simulate(data, np.ones(1), horizon=1, paths=5000, seed=7)
    expected = -np.expm1(NormalDist().inv_cdf(.05) * logs.std(ddof=0))
    assert result["terminal_var_95"] == pytest.approx(expected, abs=.002)
    assert result["probability_loss"] == pytest.approx(.5, abs=.025)
    assert result == simulate(data, np.ones(1), horizon=1, paths=5000, seed=7)
    assert result["fan"][0] == {"session": 0, "p05": 1000000, "median": 1000000, "p95": 1000000}


def test_bootstrap_preserves_joint_asset_paths_and_capital_scaling():
    logs = np.random.default_rng(14).normal(0, .01, (300, 1))
    single = simulate(frame(np.expm1(logs)), np.ones(1), "block_bootstrap", paths=500, capital=100)
    duplicated = simulate(frame(np.expm1(np.repeat(logs, 2, axis=1))), np.array([.3, .7]),
                           "block_bootstrap", paths=500, capital=200)
    assert duplicated["probability_loss"] == single["probability_loss"]
    assert duplicated["terminal_cvar_inr"] == pytest.approx(2 * single["terminal_cvar_inr"])
    assert duplicated["fan"][-1]["median"] == pytest.approx(2 * single["fan"][-1]["median"])


def test_known_rare_crash_sample_has_heavier_bootstrap_tail_than_gaussian():
    rng = np.random.default_rng(4)
    logs = rng.normal(0, .002, (1000, 1))
    logs[:50] = -.15
    data = frame(np.expm1(logs))
    gaussian = simulate(data, np.ones(1), horizon=1, paths=5000)
    bootstrap = simulate(data, np.ones(1), "block_bootstrap", horizon=1, paths=5000, block=1)
    assert bootstrap["terminal_cvar_95"] > 1.5 * gaussian["terminal_cvar_95"]


def test_historical_log_drift_and_empirical_tail_arithmetic():
    data = frame(np.full((80, 1), .001))
    result = simulate(data, np.ones(1), "block_bootstrap", horizon=10, paths=100, drift="historical_log")
    assert result["mean_terminal_return"] == pytest.approx(1.001**10 - 1)
    assert result["probability_loss"] == 0
    assert result["median_max_drawdown"] == 0
    assert terminal_tail(np.array([-.3, -.2, .1, .2]), confidence=.625)[1] == pytest.approx((.3 + .5 * .2) / 1.5)
    data.iloc[10] = np.nan
    with pytest.raises(ValueError, match="complete"):
        simulate(data, np.ones(1))


def test_replay_buy_and_hold_pnl_and_attribution_reconcile_by_hand():
    dates = pd.bdate_range("2020-01-01", periods=3)
    prices = pd.DataFrame({"A": [100, 110, 121], "B": [100, 90, 99], "^NSEI": [50, 55, 60]}, index=dates)
    result = replay(prices, {"A": 50, "B": 50}, str(dates[0].date()), str(dates[-1].date()), "2020-12-31")
    assert result["status"] == "available"
    assert [p["value_inr"] for p in result["path"]] == pytest.approx([100, 100, 110])
    assert result["holding_pnl_inr"] == pytest.approx({"A": 10.5, "B": -.5})
    assert result["pnl_inr"] == pytest.approx(sum(result["holding_pnl_inr"].values()))
    assert result["portfolio_return"] == pytest.approx(.1)
    assert result["benchmark_return"] == pytest.approx(.2)
    prices.iloc[1, 0] = np.nan
    missing = replay(prices, {"A": 50, "B": 50}, str(dates[0].date()), str(dates[-1].date()), "2020-12-31")
    assert missing["status"] == "unavailable" and missing["pnl_inr"] is None
    assert missing["path"] == []


def test_hmm_filter_matches_bayes_update_and_ignores_future_observations():
    model = GaussianHMM(np.zeros(3), np.ones(3), np.array([[-1, -1, -1], [0, 0, 0], [1, 1, 1]]),
                        np.ones((3, 3)), np.full((3, 3), .1) + np.eye(3) * .7,
                        np.array([.2, .5, .3]), 1, 0, True)
    values = np.array([[0., 0, 0], [1., 1, 1], [-1., -1, -1]])
    filtered = model.filter(values)
    likelihood, _ = model.emissions(values)
    first = model.initial * likelihood[0]
    first /= first.sum()
    second = (first @ model.transition) * likelihood[1]
    second /= second.sum()
    assert filtered[:2] == pytest.approx(np.array([first, second]))
    assert model.filter(values[:2]) == pytest.approx(filtered[:2])
    altered = values.copy()
    altered[2] = 100
    assert model.filter(altered)[:2] == pytest.approx(filtered[:2])
    # Six observations separated into two sequences produce four transitions.
    _, counts, _ = _expectations(model, np.vstack([values, values]), np.array([1, 0, 0, 1, 0, 0], dtype=bool))
    assert counts.sum() == pytest.approx(4)


def test_hmm_recovers_ordered_synthetic_states_and_finite_stochastic_parameters():
    rng = np.random.default_rng(6)
    truth = np.repeat([0, 1, 2, 1, 0, 2], 100)
    centers = np.array([[0, -2, -2], [0, 0, 0], [0, 2, 2]])
    values = centers[truth] + rng.normal(0, .2, (len(truth), 3))
    model = fit_hmm(values)
    assert model.converged
    assert (model.filter(values).argmax(axis=1) == truth).mean() > .98
    assert model.transition.sum(axis=1) == pytest.approx(np.ones(3))
    assert model.initial.sum() == pytest.approx(1)
    assert np.all(np.diff(model.means[:, 1]) > 0)


def test_past_fitted_regimes_remain_unchanged_when_future_prices_are_appended():
    rng = np.random.default_rng(27)
    dates = pd.bdate_range("2020-01-01", periods=440)
    returns = rng.normal(0, np.repeat([.004, .01, .02, .006], 110))
    prices = pd.DataFrame({"^NSEI": 100 * np.exp(np.cumsum(returns)),
                           "^INDIAVIX": np.repeat([12., 20., 30., 16.], 110) + rng.uniform(-1, 1, 440)}, index=dates)
    config = {"version": "test", "regime_output_sessions": 126, "regime_refit_sessions": 21,
              "regime_fit_window": 300, "regime_min_train": 100, "regime_max_iterations": 80,
              "regime_tolerance": 1e-5, "fallback_vix": [18, 25], "fallback_volatility": [.15, .25]}
    prefix = build_regimes(prices.iloc[:400], config)
    complete = build_regimes(prices, config)
    assert any(f["method"] == "hmm_filtered" for f in complete["fits"])
    by_date = {p["date"]: p for p in complete["points"]}
    for point in prefix["points"]:
        if point["date"] in by_date:
            other = by_date[point["date"]]
            assert point["method"] == other["method"]
            assert point["probabilities"] == pytest.approx(other["probabilities"])
    for fit in complete["fits"]:
        assert fit["train_end"] < fit["signal_start"]


def test_explicit_rule_fallback_and_missing_current_features():
    assert rule_state(np.log([1., .1, 19.]), {"fallback_vix": [18, 25], "fallback_volatility": [.15, .25]}).tolist() == [0, 1, 0]
    dates = pd.bdate_range("2020-01-01", periods=100)
    prices = pd.DataFrame({"^NSEI": 100 * np.exp(np.cumsum(np.random.default_rng(4).normal(0, .01, 100))),
                           "^INDIAVIX": 30.}, index=dates)
    config = {"version": "test", "regime_output_sessions": 21, "regime_refit_sessions": 21,
              "regime_fit_window": 300, "regime_min_train": 252, "regime_max_iterations": 80,
              "regime_tolerance": 1e-5, "fallback_vix": [18, 25], "fallback_volatility": [.15, .25]}
    prices.iloc[-1, 1] = np.nan
    report = build_regimes(prices, config)
    assert report["points"][-2]["method"] == "rule_fallback"
    assert report["points"][-2]["state"] == "Turbulent"
    assert report["points"][-1]["method"] == "unavailable"
