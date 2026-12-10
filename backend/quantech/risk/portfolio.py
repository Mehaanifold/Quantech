"""Portfolio accounting over simple returns with explicit rebalance assumptions."""

from collections.abc import Mapping

import numpy as np
import pandas as pd


def portfolio_returns(
    asset_returns: pd.DataFrame, weights: Mapping[str, float], *, daily_rebalanced: bool = False,
) -> pd.Series:
    """Aggregate either buy-and-hold drift or constant daily rebalanced weights.

    Missing values and incomplete asset mappings are rejected. A total-loss
    portfolio has zero subsequent return after its capital is exhausted.
    """
    if asset_returns.empty or asset_returns.columns.has_duplicates:
        raise ValueError("Provide nonempty, uniquely named asset returns.")
    if asset_returns.index.has_duplicates or not asset_returns.index.is_monotonic_increasing:
        raise ValueError("Sessions must be ordered and unique.")
    if set(weights) != set(asset_returns.columns):
        raise ValueError("Weights must match every return column.")
    w = np.array([weights[name] for name in asset_returns.columns], dtype=float)
    values = asset_returns.to_numpy(dtype=float)
    if not np.isfinite(w).all() or (w < 0).any() or not np.isclose(w.sum(), 1, rtol=0, atol=1e-8):
        raise ValueError("Weights must be finite, long-only and sum to one.")
    if not np.isfinite(values).all() or (values < -1).any():
        raise ValueError("Asset returns must be finite and at least -100%.")
    if daily_rebalanced:
        result = values @ w
    else:
        wealth = np.cumprod(1 + values, axis=0) @ w
        prior = np.r_[1.0, wealth[:-1]]
        result = np.divide(wealth, prior, out=np.ones_like(wealth), where=prior > 0) - 1
    return pd.Series(result, index=asset_returns.index, name="portfolio_return")
