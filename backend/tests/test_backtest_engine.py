import numpy as np
import pandas as pd
import pytest

from quantech.backtest.engine import Decision, eligible_training, evaluation_windows, run_strategy
from quantech.backtest.statistics import bootstrap_intervals, rolling_capm
from quantech.backtest.strategies import HistoricalDecisions
from quantech.ml.features import MODEL_FEATURES


def test_next_close_fill_drift_and_fee_hand_calculation():
    dates = pd.bdate_range("2020-01-01", periods=3)
    # First row belongs to the initial valuation and must never earn a return.
    returns = pd.DataFrame([[8, 8], [1, 0], [0, .1]], index=dates, columns=["A", "B"])
    signals = []

    def decide(date, weights):
        signals.append((date, weights.copy()))
        return Decision(np.array([0., 1.]), "test")

    result = run_strategy(returns, np.array([.5, .5]), decide, capital=100, cost_bps=100, max_turnover=1)
    assert len(signals) == 1
    assert signals[0][0] == dates[0]
    assert result["path"][0]["growth"] == 100
    event = result["events"][0]
    assert event["signal_date"] == str(dates[0].date())
    assert event["execution_date"] == str(dates[1].date())
    assert event["before_weights"] == pytest.approx([2 / 3, 1 / 3])
    assert event["turnover"] == pytest.approx(2 / 3)
    assert event["cost_inr"] == pytest.approx(1)
    assert result["path"][1]["growth"] == pytest.approx(149)
    assert result["path"][2]["growth"] == pytest.approx(163.9)


def test_execution_cap_is_checked_on_drifted_holdings():
    dates = pd.bdate_range("2020-01-01", periods=3)
    returns = pd.DataFrame([[0, 0], [1, 0], [0, .2]], index=dates)
    result = run_strategy(returns, np.array([.5, .5]),
                          lambda date, weights: Decision(np.array([0., 1.]), "target"),
                          capital=100, max_turnover=.5)
    assert result["events"][0]["status"] == "execution_turnover_rejected"
    assert result["events"][0]["cost_inr"] == 0
    assert result["path"][-1]["growth"] == pytest.approx(160)
    assert result["path"][-1]["weights"] == pytest.approx([.625, .375])


def test_future_return_perturbation_preserves_prior_decisions_and_path():
    rng = np.random.default_rng(18)
    dates = pd.bdate_range("2020-01-01", periods=90)
    returns = pd.DataFrame(rng.normal(0, .01, (90, 3)), index=dates)

    def run(frame):
        def policy(date, weights):
            # A genuinely history-dependent decision, not a constant mock target.
            vol = frame.loc[:date].tail(20).std().fillna(.01).to_numpy()
            target = 1 / np.maximum(vol, .001)
            return Decision(target / target.sum(), "inverse_vol")
        return run_strategy(frame, np.full(3, 1 / 3), policy, rebalance_sessions=7, max_turnover=1)

    original = run(returns)
    altered = returns.copy()
    altered.iloc[60:] = rng.normal(.05, .1, (30, 3))
    changed = run(altered)
    assert original["path"][:60] == changed["path"][:60]
    assert [e for e in original["events"] if e["execution_date"] < str(dates[60].date())] == [
        e for e in changed["events"] if e["execution_date"] < str(dates[60].date())]


def test_missing_sessions_restart_warmup_and_returns_are_never_bridged():
    dates = pd.bdate_range("2020-01-01", periods=650)
    returns = pd.DataFrame(.001, index=dates, columns=list("AB"))
    returns.iloc[300] = np.nan
    vix = pd.Series(20., index=dates)
    windows, coverage = evaluation_windows(returns, vix)
    assert [len(w) - 1 for w in windows] == [48, 97]
    assert windows[1][0] == dates[552]
    assert len(coverage) == 2
    with pytest.raises(ValueError, match="complete window"):
        run_strategy(returns, np.array([.5, .5]), lambda date, weights: Decision(None, "hold"))


def test_training_maturity_embargo_and_historical_model_future_invariance():
    rng = np.random.default_rng(42)
    dates = pd.bdate_range("2015-01-01", periods=1100)
    returns = pd.DataFrame(rng.normal(0, .01, (1100, 3)), index=dates)
    rows = pd.DataFrame(rng.normal(size=(160, len(MODEL_FEATURES))), columns=MODEL_FEATURES)
    rows["date"] = dates[100:900:5]
    rows["label_end"] = dates[120:920:5]
    rows["fwd_vol"] = rng.uniform(.05, .4, len(rows))
    signal = dates[900]
    cutoff = dates[880]
    selected = eligible_training(rows, dates, signal, 20)
    assert (selected.label_end < cutoff).all()
    assert not (selected.label_end == cutoff).any()
    config = {"embargo_sessions": 20, "minimum_training_span": 504, "seed": 42}

    def model(data, panel):
        return HistoricalDecisions(panel, panel.mean(axis=1), pd.Series(20., index=dates),
                                   data, np.eye(3), config).model_at(signal)

    baseline, audit = model(rows, returns)
    altered = rows.copy()
    altered.loc[altered.label_end >= cutoff, MODEL_FEATURES + ["fwd_vol"]] = 999
    changed_returns = returns.copy()
    changed_returns.iloc[901:] = .5
    changed, other_audit = model(altered, changed_returns)
    sample = rows[MODEL_FEATURES].iloc[:10]
    assert baseline.predict(sample) == pytest.approx(changed.predict(sample), abs=1e-12)
    assert audit == other_audit
    assert audit["label_data_through"] < audit["embargo_cutoff"] < str(signal.date())


def test_paired_bootstrap_seed_and_reference_identity():
    rng = np.random.default_rng(4)
    original = rng.normal(.0001, .01, 100)
    matrix = np.column_stack([original, original, original + .001])
    first = bootstrap_intervals(matrix, samples=100)
    assert first == bootstrap_intervals(matrix, samples=100)
    assert first[0] == first[1]
    assert first[0]["annualized_return_minus_original"] == [0, 0]
    assert first[2]["annualized_return_minus_original"][0] > 0


def test_rolling_capm_known_beta_and_alpha():
    dates = pd.bdate_range("2020-01-01", periods=90)
    benchmark = pd.Series(np.random.default_rng(4).normal(0, .01, 90), index=dates)
    result = rolling_capm(.001 + 2 * benchmark, benchmark)
    assert result.iloc[:59].isna().all().all()
    assert result.rolling_beta.iloc[59:].to_numpy() == pytest.approx(np.full(31, 2))
    assert result.rolling_alpha.iloc[59:].to_numpy() == pytest.approx(np.full(31, .252))


def test_actual_optimizer_decisions_ignore_future_prices():
    rng = np.random.default_rng(6)
    dates = pd.bdate_range("2020-01-01", periods=400)
    returns = pd.DataFrame(rng.normal(0, .008, (400, 5)), index=dates)
    config = {"optimizer_profile": "Medium", "max_turnover": .30}
    signal = dates[300]

    def decide(panel, method):
        history = HistoricalDecisions(panel, panel.mean(axis=1), pd.Series(20., index=dates),
                                      pd.DataFrame(), np.eye(5), config)
        return history.decide(method, signal, np.full(5, .2))

    changed = returns.copy()
    changed.iloc[301:] = rng.normal(.05, .2, (99, 5))
    for method in ("hrp", "minimum_variance"):
        before = decide(returns, method)
        after = decide(changed, method)
        assert before.status == after.status
        assert before.weights is not None
        assert before.weights == pytest.approx(after.weights, abs=1e-12)


def test_offline_search_has_deterministic_evaluation_budget():
    from quantech.allocation.optimizers import Constraints
    from quantech.counterfactual.search import find_counterfactual

    def predict(matrix):
        low = matrix[:, 1] / 4
        return np.column_stack([low, np.zeros(len(low)), 1 - low])
    args = (np.array([1., 0, 0]), predict, np.eye(3) * 1e-6, np.eye(3), Constraints(1, 1), 0)
    result = find_counterfactual(*args, time_budget=float("inf"), max_evaluations=12)
    other = find_counterfactual(*args, time_budget=float("inf"), max_evaluations=12)
    assert result["evaluated"] == 12
    assert result["evaluation_budget_reached"]
    assert not result["found"]
    assert result["pareto"] == other["pareto"]
