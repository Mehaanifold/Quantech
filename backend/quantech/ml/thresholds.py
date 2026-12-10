"""Risk cutoffs fitted exclusively on training continuous forward volatility."""

import numpy as np


def fit_thresholds(forward_volatility: np.ndarray) -> np.ndarray:
    values = np.asarray(forward_volatility, dtype=float)
    if not len(values) or not np.isfinite(values).all() or (values < 0).any():
        raise ValueError("Training volatilities must be finite and nonnegative.")
    cutoffs = np.quantile(values, [1 / 3, 2 / 3])
    if cutoffs[0] >= cutoffs[1]:
        raise ValueError("Training data cannot define three distinct volatility tiers.")
    return cutoffs


def label_volatility(values: np.ndarray, thresholds: np.ndarray) -> np.ndarray:
    """Low=0, Medium=1, High=2; boundary equality enters the higher tier."""
    if len(thresholds) != 2 or not np.isfinite(thresholds).all() or thresholds[0] >= thresholds[1]:
        raise ValueError("Provide two ordered finite volatility cutoffs.")
    return np.searchsorted(thresholds, np.asarray(values), side="right")
