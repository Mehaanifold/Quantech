"""Daily simple-return metrics with explicit annualization and tail conventions.

Missing observations are rejected. Align and review input sessions before calling.
Undefined ratios return None. Drawdowns include initial capital before the first
return. VaR/CVaR are signed losses, so a profitable tail can have negative loss.
"""

from dataclasses import dataclass
from math import erfc, exp, isfinite, log, sqrt
from statistics import NormalDist
from typing import Any

import numpy as np
import pandas as pd
from numpy.typing import NDArray


@dataclass(frozen=True)
class MetricConfig:
    annualization: int = 252
    risk_free_annual: float = 0.0
    confidence: float = 0.95

    def __post_init__(self) -> None:
        if type(self.annualization) is not int or self.annualization < 1:
            raise ValueError("Annualization must be a positive integer.")
        if not isfinite(self.risk_free_annual) or self.risk_free_annual <= -1:
            raise ValueError("Risk-free annual return must exceed -100%.")
        if not 0 < self.confidence < 1:
            raise ValueError("Confidence must be in (0, 1).")

    @property
    def risk_free_daily(self) -> float:
        return float((1 + self.risk_free_annual) ** (1 / self.annualization) - 1)


def _values(returns: pd.Series) -> NDArray[np.float64]:
    values = returns.to_numpy(dtype=float)
    if returns.index.has_duplicates or not returns.index.is_monotonic_increasing:
        raise ValueError("Return index must be ordered and unique.")
    if not len(values) or not np.isfinite(values).all() or (values < -1).any():
        raise ValueError("Provide finite simple returns of at least -100%, without gaps.")
    return values


def _ratio(numerator: float, denominator: float) -> float | None:
    return float(numerator / denominator) if denominator > 1e-15 else None


def drawdowns(returns: pd.Series) -> pd.Series:
    values = _values(returns)
    wealth = np.cumprod(1 + values)
    peaks = np.maximum.accumulate(np.r_[1.0, wealth])[1:]
    return pd.Series(wealth / peaks - 1, index=returns.index, name="drawdown")


def _one(returns: pd.Series, config: MetricConfig) -> dict[str, float | int | None]:
    values = _values(returns)
    n = len(values)
    periods = config.annualization
    excess = values - config.risk_free_daily
    std = float(values.std(ddof=1)) if n > 1 else None
    growth = float(np.prod(1 + values))
    annual = exp(float(np.log1p(values).sum()) * periods / n) - 1 if growth else -1.0
    drawdown = float(-drawdowns(returns).min())
    downside = float(np.sqrt(np.mean(np.minimum(excess, 0) ** 2)))
    tail_mass = (1 - config.confidence) * n
    ordered = np.sort(values)
    # Integrate the empirical quantile function over exactly the lower tail mass.
    whole = int(np.floor(tail_mass))
    partial = tail_mass - whole
    tail_sum = float(ordered[:whole].sum())
    if partial:
        tail_sum += partial * float(ordered[whole])
    historical_cvar = -tail_sum / tail_mass
    historical_var = -float(np.quantile(values, 1 - config.confidence, method="linear"))
    z = NormalDist().inv_cdf(1 - config.confidence)
    density = exp(-0.5 * z * z) / sqrt(2 * np.pi)
    return {
        "observations": n,
        "annualized_return": annual,
        "annualized_volatility": None if std is None else std * sqrt(periods),
        "sharpe": None if std is None else _ratio(float(excess.mean()) * sqrt(periods), std),
        "sortino": _ratio(float(excess.mean()) * sqrt(periods), downside),
        "max_drawdown": drawdown,
        "calmar": _ratio(annual, drawdown),
        "historical_var": historical_var,
        "historical_cvar": historical_cvar,
        "normal_var": None if std is None else -(float(values.mean()) + std * z),
        "normal_cvar": None if std is None else -float(values.mean()) + std * density / (1 - config.confidence),
    }


def risk_metrics(
    returns: pd.Series | pd.DataFrame, config: MetricConfig = MetricConfig(),
) -> dict[str, Any]:
    """Return metrics for a Series or independently for each DataFrame column.

    Volatility uses sample standard deviation. Sharpe uses arithmetic daily excess
    returns. Sortino downside deviation divides by all observations. CAGR uses
    the observation count and assumes equally spaced completed trading sessions.
    Normal tail estimates can understate heavy tails.
    """
    if isinstance(returns, pd.DataFrame):
        if returns.empty or returns.columns.has_duplicates:
            raise ValueError("Provide nonempty, uniquely named return columns.")
        return {str(name): _one(returns[name], config) for name in returns.columns}
    return _one(returns, config)


def benchmark_metrics(
    returns: pd.Series, benchmark: pd.Series, config: MetricConfig = MetricConfig(),
) -> dict[str, float | None]:
    """CAPM OLS with intercept; exact matching sessions are required.

    Alpha is daily regression intercept times annualization. Capture ratios use
    arithmetic means on benchmark up/down sessions and are decimal ratios.
    """
    if not returns.index.equals(benchmark.index):
        raise ValueError("Portfolio and benchmark must have identical session indices.")
    p, b = _values(returns), _values(benchmark)
    if len(p) < 2:
        raise ValueError("Benchmark metrics require at least two observations.")
    variance = float(b.var(ddof=1))
    beta = float(np.cov(p, b, ddof=1)[0, 1] / variance) if variance > 1e-15 else None
    alpha = None if beta is None else float(
        ((p - config.risk_free_daily).mean()
         - beta * (b - config.risk_free_daily).mean()) * config.annualization)
    active = p - b
    tracking_error = float(active.std(ddof=1) * sqrt(config.annualization))
    up, down = b > 0, b < 0
    return {
        "beta": beta,
        "jensen_alpha": alpha,
        "tracking_error": tracking_error,
        "information_ratio": _ratio(float(active.mean()) * config.annualization, tracking_error),
        "up_capture": float(p[up].mean() / b[up].mean()) if up.any() else None,
        "down_capture": float(p[down].mean() / b[down].mean()) if down.any() else None,
    }


def kupiec_test(
    returns: pd.Series, forecast_var: pd.Series, confidence: float = 0.95,
) -> dict[str, float | int]:
    """Unconditional coverage LR test for previously issued one-session loss VaR.

    A breach means return < -forecast_var. Inputs must match exactly. Forecast
    timing is the caller's responsibility. Chi-square(1) reference is asymptotic.
    """
    MetricConfig(confidence=confidence)
    values = _values(returns)
    forecasts = forecast_var.to_numpy(dtype=float)
    if not returns.index.equals(forecast_var.index) or not np.isfinite(forecasts).all():
        raise ValueError("Provide finite, session-aligned VaR forecasts.")
    n = len(values)
    breaches = int((values < -forecasts).sum())
    expected = 1 - confidence
    observed = breaches / n
    null_ll = breaches * log(expected) + (n - breaches) * log(1 - expected)
    alternative_ll = 0.0
    if breaches:
        alternative_ll += breaches * log(observed)
    if breaches < n:
        alternative_ll += (n - breaches) * log(1 - observed)
    statistic = max(0.0, 2 * (alternative_ll - null_ll))
    return {
        "observations": n, "breaches": breaches, "breach_rate": observed,
        "lr_statistic": statistic, "p_value": erfc(sqrt(statistic / 2)),
    }
