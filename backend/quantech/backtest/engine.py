"""Close signals, next-close execution, drift and proportional fee accounting."""

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd

from quantech.counterfactual.search import turnover


@dataclass
class Decision:
    weights: np.ndarray | None
    status: str
    details: dict[str, Any] = field(default_factory=dict)


def run_strategy(
    returns: pd.DataFrame, initial: np.ndarray,
    decide: Callable[[pd.Timestamp, np.ndarray], Decision],
    rebalance_sessions: int = 21, cost_bps: float = 15,
    capital: float = 1_000_000, max_turnover: float = 0.30,
) -> dict[str, Any]:
    """First index is a valuation close, its return is deliberately not earned.

    At close t a target is issued using holdings after all t returns and fees.
    Old holdings earn t+1's return, then execute at t+1's close. Turnover uses
    pre-fee drifted holdings. Fees reduce NAV pro rata before target allocation.
    Invalid/missing prices are rejected, never bridged or filled forward.
    """
    values = returns.to_numpy(dtype=float)
    if (len(returns) < 2 or returns.index.has_duplicates or not returns.index.is_monotonic_increasing
            or not np.isfinite(values).all() or (values <= -1).any()):
        raise ValueError("Use an ordered complete window with returns above -100%.")
    if (initial.shape != (returns.shape[1],) or not np.isfinite(initial).all()
            or (initial < 0).any() or not np.isclose(initial.sum(), 1, atol=1e-8, rtol=0)):
        raise ValueError("Initial weights must match assets and sum to one.")
    if (rebalance_sessions < 1 or not 0 <= cost_bps <= 1000 or capital <= 0
            or not np.isfinite(capital) or not 0 <= max_turnover <= 1):
        raise ValueError("Invalid execution settings.")
    weights = initial.copy()
    nav = float(capital)
    peak = nav
    rows = []
    events = []
    pending: tuple[pd.Timestamp, Decision] | None = None
    for position, (date, row) in enumerate(returns.iterrows()):
        previous = nav
        if position:
            holdings = weights * (1 + row.to_numpy(dtype=float))
            gross = float(holdings.sum())
            nav *= gross
            weights = holdings / gross
        moved, fee = 0.0, 0.0
        if pending is not None:
            signal, decision = pending
            status = decision.status
            before = weights.copy()
            if decision.weights is not None:
                target = np.asarray(decision.weights, dtype=float)
                if (target.shape != weights.shape or not np.isfinite(target).all() or (target < -1e-9).any()
                        or not np.isclose(target.sum(), 1, atol=1e-7, rtol=0)):
                    raise ValueError("Invalid strategy target.")
                target = np.maximum(target, 0)
                target /= target.sum()
                actual = turnover(target, weights)
                if actual > max_turnover + 1e-7:
                    status = "execution_turnover_rejected"
                else:
                    moved = actual
                    fee = nav * moved * cost_bps / 10000
                    nav -= fee
                    weights = target.copy()
            events.append({"signal_date": str(signal.date()), "execution_date": str(date.date()),
                           "status": status, "turnover": moved, "cost_inr": fee,
                           "before_weights": before.tolist(), "after_weights": weights.tolist(),
                           "details": decision.details})
            pending = None
        peak = max(peak, nav)
        rows.append({"date": str(date.date()), "growth": 100 * nav / capital,
                     "drawdown": nav / peak - 1, "net_return": nav / previous - 1 if position else 0,
                     "turnover": moved, "cost_inr": fee, "weights": weights.tolist()})
        if position % rebalance_sessions == 0 and position < len(returns) - 1:
            pending = (date, decide(date, weights.copy()))
    return {"path": rows, "events": events}


def eligible_training(data: pd.DataFrame, calendar: pd.DatetimeIndex,
                      signal: pd.Timestamp, embargo: int) -> pd.DataFrame:
    """Strict maturity plus embargo, keeping date groups together."""
    position = int(calendar.get_loc(signal))
    if position <= embargo:
        return data.iloc[:0]
    cutoff = calendar[position - embargo]
    selected = data.loc[(data.label_end < cutoff) & (data.date < cutoff)]
    if not selected.empty and not (selected.label_end < cutoff).all():
        raise ValueError("Unmatured training labels.")
    return selected


def evaluation_windows(returns: pd.DataFrame, vix: pd.Series, warmup: int = 252,
                       minimum_test: int = 21) -> tuple[list[pd.DatetimeIndex], list[dict[str, Any]]]:
    """Keep gaps in the calendar and restart warm-up after each missing row."""
    if not returns.index.equals(vix.index):
        raise ValueError("VIX and returns must use the same calendar.")
    complete = np.isfinite(returns).all(axis=1) & np.isfinite(vix)
    groups = (~complete).cumsum()
    windows, coverage = [], []
    for _, block in returns.loc[complete].groupby(groups[complete]):
        eligible = len(block) - warmup
        coverage.append({"start": str(block.index[0].date()), "end": str(block.index[-1].date()),
                         "complete_sessions": len(block), "evaluation_sessions": max(0, eligible),
                         "included": eligible >= minimum_test,
                         "reason": "eligible" if eligible >= minimum_test else "insufficient continuous warm-up/test history"})
        if eligible >= minimum_test:
            windows.append(block.index[warmup - 1:])
    return windows, coverage
