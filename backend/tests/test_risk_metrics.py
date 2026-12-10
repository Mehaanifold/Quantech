from math import log, sqrt

import numpy as np
import pandas as pd
import pytest

from quantech.risk.metrics import (
    MetricConfig, benchmark_metrics, drawdowns, kupiec_test, risk_metrics,
)
from quantech.risk.portfolio import portfolio_returns


def test_hand_calculated_metrics():
    r = pd.Series([-0.1, 0.1])
    result = risk_metrics(r, MetricConfig(annualization=2, confidence=0.5))
    assert result["annualized_return"] == pytest.approx(-0.01)
    assert result["annualized_volatility"] == pytest.approx(0.2)
    assert result["sharpe"] == pytest.approx(0)
    assert result["sortino"] == pytest.approx(0)
    assert result["max_drawdown"] == pytest.approx(0.1)
    assert result["calmar"] == pytest.approx(-0.1)
    assert result["historical_var"] == pytest.approx(0)
    assert result["historical_cvar"] == pytest.approx(0.1)
    assert result["normal_var"] == pytest.approx(0)
    assert result["normal_cvar"] == pytest.approx(sqrt(0.02) * sqrt(2 / np.pi))
    assert drawdowns(r).tolist() == pytest.approx([-0.1, -0.01])


def test_tail_integrates_fractional_observation():
    result = risk_metrics(pd.Series([-0.3, -0.1, 0.1, 0.3]),
                          MetricConfig(confidence=0.625))
    assert result["historical_cvar"] == pytest.approx((0.3 + 0.5 * 0.1) / 1.5)
    assert result["historical_var"] == pytest.approx(0.075)


def test_risk_free_downside_and_zero_denominators():
    config = MetricConfig(annualization=1, risk_free_annual=0.05)
    result = risk_metrics(pd.Series([0.1, 0.1]), config)
    assert result["sharpe"] is None
    assert result["sortino"] is None
    assert result["calmar"] is None
    result = risk_metrics(pd.Series([-0.1, 0.2]), MetricConfig(annualization=1))
    assert result["sortino"] == pytest.approx(0.05 / sqrt(0.01 / 2))


def test_total_loss_and_single_session():
    result = risk_metrics(pd.Series([-1.0, 0.0]))
    assert result["annualized_return"] == -1
    assert result["max_drawdown"] == 1
    assert risk_metrics(pd.Series([0.1]))["annualized_volatility"] is None


def test_hand_calculated_benchmark_metrics():
    benchmark = pd.Series([-0.02, 0.02, -0.01, 0.01])
    portfolio = 2 * benchmark + 0.001
    result = benchmark_metrics(portfolio, benchmark, MetricConfig(annualization=4))
    assert result["beta"] == pytest.approx(2)
    assert result["jensen_alpha"] == pytest.approx(0.004)
    assert result["tracking_error"] == pytest.approx(benchmark.std() * 2)
    assert result["information_ratio"] == pytest.approx(0.004 / (benchmark.std() * 2))
    assert result["up_capture"] == pytest.approx(2 + 0.001 / 0.015)
    assert result["down_capture"] == pytest.approx(2 - 0.001 / 0.015)
    same = benchmark_metrics(benchmark, benchmark)
    assert same["tracking_error"] == 0
    assert same["information_ratio"] is None


def test_kupiec_expected_coverage_and_boundaries():
    r = pd.Series([-0.2] + [0.01] * 9)
    var = pd.Series([0.1] * 10)
    result = kupiec_test(r, var, confidence=0.9)
    assert result["breaches"] == 1
    assert result["lr_statistic"] == pytest.approx(0, abs=1e-12)
    assert result["p_value"] == pytest.approx(1)
    zero = kupiec_test(pd.Series([0.0] * 10), var, confidence=0.9)
    assert zero["lr_statistic"] == pytest.approx(-20 * log(0.9))
    all_breaches = kupiec_test(pd.Series([-0.2] * 10), var, confidence=0.9)
    assert all_breaches["lr_statistic"] == pytest.approx(-20 * log(0.1))


def test_drift_and_daily_rebalancing_are_distinct():
    r = pd.DataFrame({"A": [1.0, 0], "B": [0, 1.0]})
    assert portfolio_returns(r, {"A": 0.5, "B": 0.5}).tolist() == pytest.approx([0.5, 1 / 3])
    assert portfolio_returns(r, {"A": 0.5, "B": 0.5},
                             daily_rebalanced=True).tolist() == [0.5, 0.5]


@pytest.mark.parametrize("values", [[], [float("nan")], [float("inf")], [-1.1]])
def test_invalid_returns(values):
    with pytest.raises(ValueError):
        risk_metrics(pd.Series(values, dtype=float))


def test_alignment_and_dataframe_support():
    frame = pd.DataFrame({"A": [0.1, -0.1], "B": [0.2, -0.2]})
    assert risk_metrics(frame)["A"] == risk_metrics(frame.A)
    with pytest.raises(ValueError):
        benchmark_metrics(frame.A, pd.Series([0.1, 0.2], index=[1, 2]))
    with pytest.raises(ValueError):
        portfolio_returns(frame, {"A": 1})
