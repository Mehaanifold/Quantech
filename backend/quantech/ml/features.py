"""Shared causal features for dataset generation and portfolio inference."""

from collections.abc import Mapping, Sequence
from typing import Any

import numpy as np
import pandas as pd

ACTIONABLE_FEATURES = [
    "beta_60", "correlation_60", "hhi", "top3", "vol_20", "vol_60",
    "drawdown_252", "skew_60", "kurtosis_60",
]
MARKET_STATE_FEATURES = ["vix", "vix_change_20"]
MODEL_FEATURES = ACTIONABLE_FEATURES + MARKET_STATE_FEATURES


class FeatureEngine:
    """Cache trailing asset statistics; no fitted transformations or future windows."""

    def __init__(self, returns: pd.DataFrame, benchmark: pd.Series, vix: pd.Series) -> None:
        if returns.empty or returns.columns.has_duplicates or returns.index.has_duplicates:
            raise ValueError("Returns require nonempty unique assets and sessions.")
        if not returns.index.is_monotonic_increasing:
            raise ValueError("Return sessions must be ordered.")
        if not returns.index.equals(benchmark.index) or not returns.index.equals(vix.index):
            raise ValueError("Asset, benchmark and VIX session calendars must match exactly.")
        finite = returns.to_numpy()
        if np.isinf(finite).any() or (finite < -1).any():
            raise ValueError("Simple returns must be at least -100%, with missing data explicit.")
        self.returns = returns
        self.benchmark = benchmark
        self.vix = vix
        self.betas = returns.rolling(60, min_periods=60).cov(benchmark).div(
            benchmark.rolling(60, min_periods=60).var(), axis=0)
        order = pd.MultiIndex.from_product([returns.index, returns.columns])
        self.correlations = returns.rolling(60, min_periods=60).corr().reindex(
            index=order, columns=returns.columns).to_numpy().reshape(
                len(returns), len(returns.columns), len(returns.columns))

    def portfolio_returns(self, weights: Mapping[str, float]) -> pd.Series:
        self._weights(weights)
        active = {name: value for name, value in weights.items() if value > 0}
        return self.returns[list(active)].mul(pd.Series(active)).sum(axis=1, min_count=len(active))

    def _weights(self, weights: Mapping[str, float]) -> np.ndarray:
        if set(weights) != set(self.returns.columns):
            raise ValueError("Weights must match the experimental asset universe.")
        w = np.array([weights[name] for name in self.returns.columns], dtype=float)
        if not np.isfinite(w).all() or (w < 0).any() or not np.isclose(w.sum(), 1, atol=1e-8, rtol=0):
            raise ValueError("Weights must be finite, long-only and sum to one.")
        return w

    def compute_features(
        self, weights: Mapping[str, float], as_of_dates: Sequence[Any] | None = None,
    ) -> pd.DataFrame:
        w = self._weights(weights)
        active = np.flatnonzero(w > 0)
        positive = w[active]
        returns = self.portfolio_returns(weights)
        result = pd.DataFrame(index=self.returns.index)
        result["beta_60"] = self.betas.iloc[:, active].to_numpy() @ positive
        if len(active) == 1:
            result["correlation_60"] = 0.0
        else:
            correlations = self.correlations[:, active][:, :, active]
            # Exclude the diagonal. Weights on each unordered pair enter twice.
            numerator = np.einsum("i,tij,j->t", positive, correlations, positive) - (positive ** 2).sum()
            result["correlation_60"] = numerator / (1 - (positive ** 2).sum())
        result["hhi"] = float((w ** 2).sum())
        result["top3"] = float(np.sort(w)[-3:].sum())
        for days in (5, 20, 22, 60):
            result[f"vol_{days}"] = returns.rolling(days, min_periods=days).std() * np.sqrt(252)
        result["vol_1"] = returns.abs() * np.sqrt(252)

        def drawdown(window: np.ndarray) -> float:
            wealth = np.cumprod(1 + window)
            return float(wealth[-1] / max(1.0, float(wealth.max())) - 1)

        result["drawdown_252"] = returns.rolling(252, min_periods=252).apply(drawdown, raw=True)
        result["skew_60"] = returns.rolling(60, min_periods=60).skew()
        result["kurtosis_60"] = returns.rolling(60, min_periods=60).kurt()
        result["vix"] = self.vix
        result["vix_change_20"] = self.vix / self.vix.shift(20) - 1
        # An EWMA baseline has a strict 60-session validity mask across gaps.
        result["ewma_vol"] = returns.ewm(span=60, adjust=False, min_periods=60).std() * np.sqrt(252)
        result.loc[returns.rolling(60).count() < 60, "ewma_vol"] = np.nan
        result = result.replace([np.inf, -np.inf], np.nan)
        return result if as_of_dates is None else result.loc[list(as_of_dates)]
