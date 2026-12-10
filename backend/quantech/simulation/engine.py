"""Shrunk log-Gaussian and joint moving-block simulations of buy-and-hold NAV."""

from typing import Any

import numpy as np
import pandas as pd
from sklearn.covariance import LedoitWolf


def terminal_tail(values: np.ndarray, confidence: float = 0.95) -> tuple[float, float]:
    """Signed-loss VaR and exact empirical lower-tail integral, including ties."""
    if not len(values) or not np.isfinite(values).all() or not 0 < confidence < 1:
        raise ValueError("Tail estimation needs finite observations and confidence in (0, 1).")
    ordered = np.sort(values)
    mass = len(values) * (1 - confidence)
    whole = int(np.floor(mass))
    partial = mass - whole
    tail = ordered[:whole].sum() + (partial * ordered[whole] if partial else 0)
    return -float(np.quantile(values, 1 - confidence)), -float(tail / mass)


def frequency_interval(count: int, n: int) -> list[float]:
    """Wilson interval describes simulation sampling error, not model error."""
    z, probability = 1.959963984540054, count / n
    denominator = 1 + z * z / n
    center = (probability + z * z / (2 * n)) / denominator
    radius = z * np.sqrt(probability * (1 - probability) / n + z * z / (4 * n * n)) / denominator
    return [max(0, float(center - radius)), min(1, float(center + radius))]


def simulate(
    returns: pd.DataFrame, weights: np.ndarray, method: str = "gaussian", *,
    horizon: int = 20, paths: int = 2000, block: int = 5, seed: int = 42,
    drift: str = "zero_log", target_return: float = 0.05, capital: float = 1_000_000,
) -> dict[str, Any]:
    values = returns.to_numpy(dtype=float)
    if (len(values) < 60 or not np.isfinite(values).all() or (values <= -1).any()
            or returns.index.has_duplicates or not returns.index.is_monotonic_increasing):
        raise ValueError("Simulation requires at least sixty complete ordered return sessions above -100%.")
    if (weights.shape != (values.shape[1],) or not np.isfinite(weights).all() or (weights < 0).any()
            or not np.isclose(weights.sum(), 1, rtol=0, atol=1e-8)):
        raise ValueError("Simulation weights must match assets and sum to one.")
    if (method not in ("gaussian", "block_bootstrap") or drift not in ("zero_log", "historical_log")
            or horizon < 1 or paths < 2 or not 1 <= block <= len(values) or capital <= 0):
        raise ValueError("Invalid simulation settings.")
    logs = np.log1p(values)
    mean = logs.mean(axis=0) if drift == "historical_log" else np.zeros(values.shape[1])
    rng = np.random.default_rng(seed)
    covariance = np.atleast_2d(LedoitWolf().fit(logs).covariance_)
    if method == "gaussian":
        eigenvalues, eigenvectors = np.linalg.eigh(covariance)
        root = eigenvectors @ np.diag(np.sqrt(np.maximum(eigenvalues, 0)))
        increments = rng.normal(size=(paths, horizon, len(weights))) @ root.T + mean
    else:
        # Joint indices preserve cross-asset dependence. Each block stays inside
        # the observed window; joins do not pretend to be observed transitions.
        starts = rng.integers(0, len(logs) - block + 1, size=(paths, int(np.ceil(horizon / block))))
        indices = (starts[:, :, None] + np.arange(block)).reshape(paths, -1)[:, :horizon]
        centered = logs - logs.mean(axis=0) + mean
        increments = centered[indices]
    asset_growth = np.exp(np.cumsum(increments, axis=1))
    wealth = np.concatenate([np.ones((paths, 1)), asset_growth @ weights], axis=1)
    if not np.isfinite(wealth).all():
        raise ValueError("Simulation overflowed; review the source return distribution.")
    terminal = wealth[:, -1] - 1
    var, cvar = terminal_tail(terminal)
    quantiles = np.quantile(wealth, [.05, .5, .95], axis=0)
    drawdowns = 1 - wealth / np.maximum.accumulate(wealth, axis=1)
    return {
        "method": method, "seed": seed, "paths": paths, "horizon_sessions": horizon,
        "block_sessions": block if method == "block_bootstrap" else None, "drift": drift,
        "fit_start": str(returns.index[0].date()), "fit_end": str(returns.index[-1].date()),
        "fit_sessions": len(returns), "portfolio_value_inr": capital, "target_return": target_return,
        "probability_loss": float((terminal < 0).mean()),
        "probability_target": float((terminal >= target_return).mean()),
        "loss_frequency_interval_95": frequency_interval(int((terminal < 0).sum()), paths),
        "target_frequency_interval_95": frequency_interval(int((terminal >= target_return).sum()), paths),
        "mean_terminal_return": float(terminal.mean()), "median_terminal_return": float(np.median(terminal)),
        "terminal_return_p05": float(np.quantile(terminal, .05)),
        "terminal_return_p95": float(np.quantile(terminal, .95)),
        "terminal_var_95": var, "terminal_cvar_95": cvar,
        "terminal_var_inr": var * capital, "terminal_cvar_inr": cvar * capital,
        "median_max_drawdown": float(np.median(drawdowns.max(axis=1))),
        "p95_max_drawdown": float(np.quantile(drawdowns.max(axis=1), .95)),
        "fan": [{"session": i, "p05": float(quantiles[0, i] * capital),
                 "median": float(quantiles[1, i] * capital), "p95": float(quantiles[2, i] * capital)}
                for i in range(horizon + 1)],
    }
