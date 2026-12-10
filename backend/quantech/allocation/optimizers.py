"""HRP and constrained minimum variance on Ledoit-Wolf covariance."""

from dataclasses import dataclass
from typing import Any

import cvxpy
import numpy as np
import pandas as pd
from scipy.cluster.hierarchy import leaves_list, linkage
from scipy.spatial.distance import squareform
from sklearn.covariance import LedoitWolf

# CVXPY constructs its expression namespace dynamically.
cp: Any = cvxpy


@dataclass(frozen=True)
class Constraints:
    max_asset: float = 0.4
    max_sector: float = 0.6
    max_volatility: float | None = None

    def __post_init__(self) -> None:
        if not 0 < self.max_asset <= 1 or not 0 < self.max_sector <= 1:
            raise ValueError("Weight caps must be in (0, 1].")
        if self.max_volatility is not None and (not np.isfinite(self.max_volatility) or self.max_volatility <= 0):
            raise ValueError("Volatility ceiling must be positive and finite.")


def risk_tier_to_constraints(tier: str) -> Constraints:
    """Research profile ceilings in annualized volatility; never a tier guarantee."""
    profiles = {
        "Low": Constraints(0.25, 0.4, 0.10),
        "Medium": Constraints(0.35, 0.5, 0.18),
        "High": Constraints(0.4, 0.6, 0.30),
    }
    if tier not in profiles:
        raise ValueError("Unknown risk profile.")
    return profiles[tier]


def shrunk_covariance(returns: pd.DataFrame) -> np.ndarray:
    """Daily covariance. Require a complete, ordered common estimation window."""
    values = returns.to_numpy(dtype=float)
    if len(returns) < 60 or returns.shape[1] < 2 or not np.isfinite(values).all():
        raise ValueError("Use at least sixty complete sessions and two assets.")
    if returns.index.has_duplicates or not returns.index.is_monotonic_increasing or returns.columns.has_duplicates:
        raise ValueError("Estimation assets and sessions must be ordered and unique.")
    covariance = np.asarray(LedoitWolf().fit(values).covariance_, dtype=float)
    if (np.diag(covariance) <= 0).any():
        raise ValueError("Positive asset variances are required.")
    return covariance


def hrp_weights(covariance: np.ndarray) -> np.ndarray:
    """Single linkage, leaf ordering and inverse-variance recursive bisection."""
    n = len(covariance)
    deviations = np.sqrt(np.diag(covariance))
    correlation = np.clip(covariance / np.outer(deviations, deviations), -1, 1)
    distance = np.sqrt(np.maximum(0, (1 - correlation) / 2))
    np.fill_diagonal(distance, 0)
    order = leaves_list(linkage(squareform(distance, checks=False), method="single"))
    weights = np.ones(n)
    clusters = [order.tolist()]
    while clusters:
        next_clusters = []
        for cluster in clusters:
            if len(cluster) < 2:
                continue
            middle = len(cluster) // 2
            left, right = cluster[:middle], cluster[middle:]
            variances = []
            for block in (left, right):
                sub = covariance[np.ix_(block, block)]
                inverse = 1 / np.diag(sub)
                inverse /= inverse.sum()
                variances.append(float(inverse @ sub @ inverse))
            allocation = variances[1] / sum(variances)
            weights[left] *= allocation
            weights[right] *= 1 - allocation
            next_clusters.extend([left, right])
        clusters = next_clusters
    return weights / weights.sum()


def feasible(
    weights: np.ndarray, covariance: np.ndarray, sectors: np.ndarray,
    limits: Constraints, original: np.ndarray | None = None,
    locked: tuple[int, ...] = (), max_turnover: float | None = None,
    tolerance: float = 1e-7,
) -> bool:
    if not np.isfinite(weights).all() or abs(weights.sum() - 1) > tolerance or weights.min() < -tolerance:
        return False
    if weights.max() > limits.max_asset + tolerance or (sectors @ weights > limits.max_sector + tolerance).any():
        return False
    if limits.max_volatility is not None and np.sqrt(max(0, weights @ covariance @ weights) * 252) > limits.max_volatility + tolerance:
        return False
    if original is not None:
        if any(abs(weights[i] - original[i]) > tolerance for i in locked):
            return False
        if max_turnover is not None and np.abs(weights - original).sum() / 2 > max_turnover + tolerance:
            return False
    return True


def optimize(
    covariance: np.ndarray, sectors: np.ndarray, limits: Constraints,
    method: str = "minimum_variance", original: np.ndarray | None = None,
    locked: tuple[int, ...] = (), max_turnover: float | None = None,
) -> tuple[np.ndarray | None, str]:
    """HRP is projected to the nearest feasible vector when caps require it."""
    n = len(covariance)
    target = hrp_weights(covariance) if method == "hrp" else np.full(n, 1 / n)
    if method not in ("hrp", "minimum_variance", "equal_weight"):
        raise ValueError("Unknown allocation method.")
    weights = cp.Variable(n)
    restrictions = [weights >= 0, cp.sum(weights) == 1, weights <= limits.max_asset,
                    sectors @ weights <= limits.max_sector]
    variance = cp.quad_form(weights, cp.psd_wrap(covariance))
    if limits.max_volatility is not None:
        restrictions.append(variance <= limits.max_volatility ** 2 / 252)
    if original is not None:
        for index in locked:
            restrictions.append(weights[index] == original[index])
        if max_turnover is not None:
            restrictions.append(cp.norm1(weights - original) <= 2 * max_turnover)
    objective = variance if method == "minimum_variance" else cp.sum_squares(weights - target)
    problem = cp.Problem(cp.Minimize(objective), restrictions)
    try:
        problem.solve(solver="CLARABEL", tol_gap_abs=1e-10, tol_feas=1e-10, tol_gap_rel=1e-10)
    except cp.error.SolverError:
        return None, "solver_failed"
    if weights.value is None or problem.status not in ("optimal", "optimal_inaccurate"):
        return None, "infeasible"
    result = np.asarray(weights.value, dtype=float)
    # Tiny numerical negatives are clipped only after independent feasibility.
    if not feasible(result, covariance, sectors, limits, original, locked, max_turnover):
        return None, "constraint_verification_failed"
    result = np.maximum(result, 0)
    if not feasible(result, covariance, sectors, limits, original, locked, max_turnover):
        return None, "constraint_verification_failed"
    label = "projected_hrp" if method == "hrp" and np.max(np.abs(result - target)) > 1e-7 else method
    if method == "equal_weight" and np.max(np.abs(result - target)) > 1e-7:
        label = "constrained_equal_weight"
    return result, label
