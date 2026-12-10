"""Paired moving-block uncertainty and trailing CAPM diagnostics."""

import numpy as np
import pandas as pd


def bootstrap_intervals(matrix: np.ndarray, samples: int = 500, block: int = 21,
                        seed: int = 42) -> list[dict[str, list[float]]]:
    """Joint circular-block resampling, conditional on this observed window.

    Intervals describe sampling variation only, without model refits or repeated
    universe selection. The first column is the original-holdings reference.
    """
    n, strategies = matrix.shape
    if n < 2 or not np.isfinite(matrix).all() or (matrix <= -1).any() or samples < 2 or block < 1:
        raise ValueError("Invalid bootstrap observations or settings.")
    rng = np.random.default_rng(seed)
    starts = rng.integers(0, n, size=(samples, int(np.ceil(n / block))))
    indices = ((starts[:, :, None] + np.arange(block)) % n).reshape(samples, -1)[:, :n]
    draws = matrix[indices]
    annual = np.expm1(np.log1p(draws).mean(axis=1) * 252)
    volatility = draws.std(axis=1, ddof=1) * np.sqrt(252)
    excess = annual - annual[:, [0]]
    return [{"annualized_return": np.quantile(annual[:, i], [0.025, 0.975]).tolist(),
             "annualized_volatility": np.quantile(volatility[:, i], [0.025, 0.975]).tolist(),
             "annualized_return_minus_original": np.quantile(excess[:, i], [0.025, 0.975]).tolist()}
            for i in range(strategies)]


def rolling_capm(returns: pd.Series, benchmark: pd.Series, window: int = 60) -> pd.DataFrame:
    if not returns.index.equals(benchmark.index):
        raise ValueError("Rolling CAPM calendars must match.")
    beta = returns.rolling(window).cov(benchmark) / benchmark.rolling(window).var().replace(0, np.nan)
    alpha = (returns.rolling(window).mean() - beta * benchmark.rolling(window).mean()) * 252
    return pd.DataFrame({"rolling_beta": beta, "rolling_alpha": alpha}).replace([np.inf, -np.inf], np.nan)
