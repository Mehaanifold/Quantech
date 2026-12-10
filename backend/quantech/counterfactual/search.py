"""Deterministic sparse-transfer beam search with explicit best-examined outcomes."""

from collections.abc import Callable
from math import ceil
from time import monotonic
from typing import Any

import numpy as np

from quantech.allocation.optimizers import Constraints, feasible


def turnover(weights: np.ndarray, original: np.ndarray) -> float:
    return float(np.abs(weights - original).sum() / 2)


def find_counterfactual(
    original: np.ndarray, predict: Callable[[np.ndarray], np.ndarray],
    covariance: np.ndarray, sectors: np.ndarray, limits: Constraints,
    target: int, locked: tuple[int, ...] = (), max_turnover: float = 0.30,
    step: float = 0.01, minimum_probability: float = 0.55,
    beam_width: int = 5, top_k: int = 5, time_budget: float = 4.0,
    max_evaluations: int | None = None,
) -> dict[str, Any]:
    """Return lowest-turnover qualifying portfolio examined, without optimality claims.

    Each depth transfers at most step capital. Depth derives from the budget.
    Intermediate states may move toward caps and risk ceilings from an initially
    violating portfolio. Only independently feasible states can qualify.
    """
    started = monotonic()
    if (not 0 <= max_turnover <= 1 or step <= 0 or target not in (0, 1, 2)
            or (max_evaluations is not None and max_evaluations < 1)):
        raise ValueError("Invalid target, turnover budget or transfer step.")
    initial_probability = predict(original[None, :])[0]

    def qualifies(weights: np.ndarray, probability: np.ndarray) -> bool:
        return bool(probability.argmax() <= target and probability[:target + 1].sum() >= minimum_probability
                    and feasible(weights, covariance, sectors, limits, original, locked, max_turnover))

    initial = (original.copy(), initial_probability)
    if qualifies(*initial):
        return {"found": True, "weights": original.copy(), "probabilities": initial_probability,
                "pareto": [{"turnover": 0.0, "probability": float(initial_probability[:target + 1].sum())}],
                "evaluated": 1, "timed_out": False, "depth_reached": 0}
    beam = [initial]
    best = initial
    found = None
    pareto = {0.0: float(initial_probability[:target + 1].sum())}
    seen = {tuple(np.round(original, 12))}
    evaluated = 1
    timed_out = False
    evaluation_budget_reached = False
    depth_reached = 0
    unlocked = [i for i in range(len(original)) if i not in locked]
    depth_limit = int(ceil(max_turnover / step - 1e-10)) + 2 * len(original)
    for depth in range(depth_limit):
        if monotonic() - started >= time_budget:
            timed_out = True
            break
        candidates = []
        for weights, _ in beam:
            marginal = covariance @ weights
            donors = sorted(unlocked, key=lambda i: (-weights[i], -marginal[i], i))[:top_k]
            receivers = sorted(unlocked, key=lambda i: (marginal[i], i))[:top_k]
            for donor in donors:
                for receiver in receivers:
                    if donor == receiver or weights[donor] <= 1e-12:
                        continue
                    candidate = weights.copy()
                    amount = min(step, weights[donor], max_turnover - turnover(weights, original))
                    if amount <= 1e-12:
                        continue
                    candidate[donor] -= amount
                    candidate[receiver] += amount
                    key = tuple(np.round(candidate, 12))
                    moved = turnover(candidate, original)
                    if (key in seen or moved > max_turnover + 1e-9
                            or moved <= turnover(weights, original) + 1e-10):
                        continue
                    # Prevent a step worsening an existing asset/sector violation.
                    if candidate.max() > max(weights.max(), limits.max_asset) + 1e-9:
                        continue
                    if (sectors @ candidate > np.maximum(sectors @ weights, limits.max_sector) + 1e-9).any():
                        continue
                    seen.add(key)
                    candidates.append(candidate)
        if not candidates:
            break
        if max_evaluations is not None:
            remaining = max_evaluations - evaluated
            if remaining <= 0:
                evaluation_budget_reached = True
                break
            if len(candidates) > remaining:
                candidates = candidates[:remaining]
                evaluation_budget_reached = True
        matrix = np.array(candidates)
        probabilities = predict(matrix)
        evaluated += len(matrix)
        depth_reached = depth + 1
        ranking = []
        for weights, probability in zip(matrix, probabilities, strict=True):
            moved = turnover(weights, original)
            chance = float(probability[:target + 1].sum())
            level = round(moved, 10)
            pareto[level] = max(pareto.get(level, 0), chance)
            score = chance - 0.5 * moved
            best_score = float(best[1][:target + 1].sum()) - 0.5 * turnover(best[0], original)
            if score > best_score + 1e-12:
                best = (weights, probability)
            if qualifies(weights, probability):
                if found is None or moved < turnover(found[0], original) - 1e-12:
                    found = (weights, probability)
            ranking.append((score, weights, probability))
        ranking.sort(key=lambda row: (-round(row[0], 12), float(row[1] @ covariance @ row[1])))
        beam = [(weights, probability) for _, weights, probability in ranking[:beam_width]]
        if found is not None:
            break
        if evaluation_budget_reached:
            break
    if found is not None:
        best = found
        # Undo net changes one pair at a time while preserving the full target.
        for _ in range(depth_limit + 1):
            if monotonic() - started >= time_budget:
                timed_out = True
                break
            changed = False
            donors = np.flatnonzero(best[0] < original - 1e-9).tolist()
            receivers = np.flatnonzero(best[0] > original + 1e-9).tolist()
            for donor in donors:
                for receiver in receivers:
                    if max_evaluations is not None and evaluated >= max_evaluations:
                        evaluation_budget_reached = True
                        break
                    candidate = best[0].copy()
                    amount = min(step, original[donor] - candidate[donor], candidate[receiver] - original[receiver])
                    candidate[donor] += amount
                    candidate[receiver] -= amount
                    probability = predict(candidate[None, :])[0]
                    evaluated += 1
                    if qualifies(candidate, probability):
                        best = (candidate, probability)
                        changed = True
                        break
                if changed or evaluation_budget_reached:
                    break
            if not changed or evaluation_budget_reached:
                break
    level = round(turnover(best[0], original), 10)
    pareto[level] = max(pareto.get(level, 0), float(best[1][:target + 1].sum()))
    return {"found": found is not None, "weights": best[0], "probabilities": best[1],
            "pareto": [{"turnover": level, "probability": chance} for level, chance in sorted(pareto.items())],
            "evaluated": evaluated, "timed_out": timed_out, "depth_reached": depth_reached,
            "evaluation_budget_reached": evaluation_budget_reached}
