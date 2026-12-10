"""Shared causal features for dataset generation and portfolio inference."""

from collections.abc import Mapping, Sequence
from typing import Any, cast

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
        if as_of_dates is not None and len(as_of_dates) == 1 and as_of_dates[0] == self.returns.index[-1]:
            latest = self.compute_latest_features_batch(w[None, :])
            latest.index = pd.DatetimeIndex([self.returns.index[-1]])
            return latest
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

        if as_of_dates is None:
            result["drawdown_252"] = returns.rolling(252, min_periods=252).apply(drawdown, raw=True)
        else:
            result["drawdown_252"] = np.nan
            for date in as_of_dates:
                position = cast(int, returns.index.get_loc(date))
                window = returns.iloc[max(0, position - 251):position + 1]
                if len(window) == 252 and window.notna().all():
                    result.loc[date, "drawdown_252"] = drawdown(window.to_numpy())
        result["skew_60"] = returns.rolling(60, min_periods=60).skew()
        result["kurtosis_60"] = returns.rolling(60, min_periods=60).kurt()
        result["vix"] = self.vix
        result["vix_change_20"] = self.vix / self.vix.shift(20) - 1
        # An EWMA baseline has a strict 60-session validity mask across gaps.
        result["ewma_vol"] = returns.ewm(span=60, adjust=False, min_periods=60).std() * np.sqrt(252)
        result.loc[returns.rolling(60).count() < 60, "ewma_vol"] = np.nan
        result = result.replace([np.inf, -np.inf], np.nan)
        return result if as_of_dates is None else result.loc[list(as_of_dates)]

    def compute_latest_features_batch(self, weights: np.ndarray) -> pd.DataFrame:
        """Vectorize the same trailing feature definitions across candidate weights."""
        if weights.ndim != 2 or weights.shape[1] != len(self.returns.columns):
            raise ValueError("Candidate matrix must match the feature universe.")
        if not np.isfinite(weights).all() or (weights < 0).any() or not np.allclose(weights.sum(axis=1), 1, atol=1e-8, rtol=0):
            raise ValueError("Candidate weights must be finite, long-only and sum to one.")
        raw = self.returns.to_numpy(dtype=float)
        paths = np.nan_to_num(raw, nan=0) @ weights.T
        paths[(np.isnan(raw).astype(int) @ (weights > 0).T.astype(int)) > 0] = np.nan
        frame = pd.DataFrame(paths)
        result = pd.DataFrame(index=np.arange(len(weights)))
        beta = self.betas.iloc[-1].to_numpy()
        result["beta_60"] = weights @ np.nan_to_num(beta, nan=0)
        result.loc[(weights[:, ~np.isfinite(beta)] > 0).any(axis=1), "beta_60"] = np.nan
        i, j = np.triu_indices(len(self.returns.columns), k=1)
        pair_weights = weights[:, i] * weights[:, j]
        correlation = self.correlations[-1, i, j]
        denominator = pair_weights.sum(axis=1)
        result["correlation_60"] = np.divide(
            pair_weights @ np.nan_to_num(correlation, nan=0), denominator,
            out=np.zeros(len(weights)), where=denominator > 0)
        result.loc[(pair_weights[:, ~np.isfinite(correlation)] > 0).any(axis=1), "correlation_60"] = np.nan
        result["hhi"] = (weights ** 2).sum(axis=1)
        result["top3"] = np.sort(weights, axis=1)[:, -3:].sum(axis=1)
        for days in (5, 20, 22, 60):
            result[f"vol_{days}"] = frame.tail(days).std().to_numpy() * np.sqrt(252)
            result.loc[frame.tail(days).notna().sum().to_numpy() < days, f"vol_{days}"] = np.nan
        result["vol_1"] = np.abs(paths[-1]) * np.sqrt(252)
        wealth = np.cumprod(1 + paths[-252:], axis=0)
        result["drawdown_252"] = wealth[-1] / np.maximum(1, np.max(wealth, axis=0)) - 1
        if len(paths) < 252:
            result["drawdown_252"] = np.nan
        result["skew_60"] = frame.tail(60).rolling(60).skew().iloc[-1].to_numpy()
        result["kurtosis_60"] = frame.tail(60).rolling(60).kurt().iloc[-1].to_numpy()
        result["vix"] = self.vix.iloc[-1]
        result["vix_change_20"] = self.vix.iloc[-1] / self.vix.iloc[-21] - 1 if len(self.vix) > 20 else np.nan
        result["ewma_vol"] = frame.ewm(span=60, adjust=False, min_periods=60).std().iloc[-1].to_numpy() * np.sqrt(252)
        result.loc[frame.tail(60).notna().sum().to_numpy() < 60, "ewma_vol"] = np.nan
        return result.replace([np.inf, -np.inf], np.nan)
