"""Three-state diagonal Gaussian HMM with segmented Baum-Welch estimation.

Only training uses forward/backward expectations. Public inference uses the
forward filter. Gaps reset sequence priors and never count as transitions.
"""

from dataclasses import dataclass

import numpy as np


@dataclass
class GaussianHMM:
    center: np.ndarray
    scale: np.ndarray
    means: np.ndarray
    variances: np.ndarray
    transition: np.ndarray
    initial: np.ndarray
    iterations: int
    log_likelihood: float
    converged: bool

    def emissions(self, values: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        x = (values - self.center) / self.scale
        log_density = -.5 * (np.log(2 * np.pi * self.variances)[None, :, :]
                              + (x[:, None, :] - self.means) ** 2 / self.variances).sum(axis=2)
        shifts = log_density.max(axis=1)
        return np.exp(log_density - shifts[:, None]), shifts

    def filter(self, values: np.ndarray, breaks: np.ndarray | None = None,
               previous: np.ndarray | None = None) -> np.ndarray:
        likelihood, _ = self.emissions(values)
        alpha = np.empty_like(likelihood)
        for t in range(len(values)):
            prior = self.initial if (t == 0 and previous is None) or (breaks is not None and breaks[t]) else (
                previous @ self.transition if t == 0 else alpha[t - 1] @ self.transition)
            probability = prior * likelihood[t]
            alpha[t] = probability / probability.sum()
        return alpha


def _expectations(model: GaussianHMM, values: np.ndarray, breaks: np.ndarray) -> tuple[np.ndarray, np.ndarray, float]:
    likelihood, shifts = model.emissions(values)
    n = len(values)
    alpha = np.empty((n, 3))
    scales = np.empty(n)
    for t in range(n):
        prior = model.initial if breaks[t] else alpha[t - 1] @ model.transition
        weighted = prior * likelihood[t]
        scales[t] = weighted.sum()
        alpha[t] = weighted / scales[t]
    beta = np.ones((n, 3))
    for t in range(n - 2, -1, -1):
        if not breaks[t + 1]:
            beta[t] = model.transition @ (likelihood[t + 1] * beta[t + 1]) / scales[t + 1]
    gamma = alpha * beta
    gamma /= gamma.sum(axis=1, keepdims=True)
    xi = alpha[:-1, :, None] * model.transition[None, :, :] * (likelihood[1:] * beta[1:])[:, None, :]
    xi /= scales[1:, None, None]
    xi[breaks[1:]] = 0
    return gamma, xi.sum(axis=0), float((np.log(scales) + shifts).sum())


def fit_hmm(values: np.ndarray, breaks: np.ndarray | None = None,
            max_iterations: int = 80, tolerance: float = 1e-5) -> GaussianHMM:
    if values.ndim != 2 or values.shape[1] != 3 or len(values) < 60 or not np.isfinite(values).all():
        raise ValueError("HMM requires sixty finite observations of three market features.")
    if np.ptp(values[:, 1]) < 1e-6:
        raise ValueError("Insufficient volatility variation for three distinct states.")
    resets = np.zeros(len(values), dtype=bool) if breaks is None else breaks.copy()
    resets[0] = True
    center, scale = values.mean(axis=0), values.std(axis=0)
    scale = np.maximum(scale, 1e-6)
    x = (values - center) / scale
    groups = np.array_split(np.argsort(x[:, 1], kind="stable"), 3)
    means = np.array([x[g].mean(axis=0) for g in groups])
    variances = np.array([np.maximum(x[g].var(axis=0), .05) for g in groups])
    model = GaussianHMM(center, scale, means, variances, np.full((3, 3), .025) + np.eye(3) * .925,
                        np.full(3, 1 / 3), 0, -np.inf, False)
    previous_score = -np.inf
    for iteration in range(max_iterations):
        gamma, transitions, score = _expectations(model, values, resets)
        if not np.isfinite(score):
            raise ValueError("Nonfinite HMM likelihood.")
        model.iterations = iteration + 1
        model.log_likelihood = score
        if iteration >= 5 and abs(score - previous_score) / len(values) <= tolerance:
            model.converged = True
            break
        counts = gamma.sum(axis=0)
        if (counts < max(5, .02 * len(values))).any():
            raise ValueError("A fitted HMM state has insufficient support.")
        model.initial = gamma[resets].sum(axis=0) + 1e-3
        model.initial /= model.initial.sum()
        model.transition = transitions + 1e-3
        model.transition /= model.transition.sum(axis=1, keepdims=True)
        model.means = gamma.T @ x / counts[:, None]
        model.variances = np.maximum(np.einsum("tk,tkf->kf", gamma, (x[:, None, :] - model.means) ** 2)
                                     / counts[:, None], .01)
        previous_score = score
    # Stable semantic labels use training-only expected log trailing volatility.
    order = np.argsort(model.means[:, 1], kind="stable")
    model.means, model.variances = model.means[order], model.variances[order]
    model.initial = model.initial[order]
    model.transition = model.transition[np.ix_(order, order)]
    return model
