"""Estimate exit capacity in INR using completed sessions of traded value."""

from collections.abc import Mapping, Sequence
from math import ceil, isfinite
from statistics import median
from typing import Literal, NotRequired, TypedDict, cast


class HoldingResult(TypedDict):
    status: Literal["unknown", "estimated", "zero_capacity"]
    days_to_exit: int | None
    daily_capacity_inr: NotRequired[float]
    sellable_inr: NotRequired[float]


class LiquidityResult(TypedDict):
    holdings: dict[str, HoldingResult]
    portfolio_value_inr: float
    estimated_sellable_inr: float
    known_unsold_inr: float
    unknown_inr: float
    coverage_fraction: float


def analyze_liquidity(
    positions_inr: Mapping[str, float],
    traded_values_inr: Mapping[str, Sequence[float | None]],
    *,
    participation: float = 0.10,
    volume_multiplier: float = 1.0,
    horizon_days: int = 5,
    window: int = 20,
) -> LiquidityResult:
    """Use the last window sessions ending as of the report date, oldest first.

    Inputs are aligned to the exchange calendar by the caller. A missing value
    is unknown, while a genuine zero-volume day belongs in the median.
    Positions exit concurrently at a constant fraction of typical daily value.
    """
    if not 0 < participation <= 1 or not 0 < volume_multiplier <= 1:
        raise ValueError("Participation and volume multiplier must be in (0, 1].")
    if any(type(n) is not int or n < 1 for n in (window, horizon_days)):
        raise ValueError("Window and horizon must be positive whole trading days.")
    if any(not isfinite(v) or v < 0 for v in positions_inr.values()):
        raise ValueError("Positions must be finite and long-only.")
    total = sum(positions_inr.values())
    if not isfinite(total) or total <= 0:
        raise ValueError("Portfolio must have positive value.")
    rows: dict[str, HoldingResult] = {}
    unknown = sellable = 0.0
    for asset, value in positions_inr.items():
        if not value:
            continue
        history = traded_values_inr.get(asset, ())[-window:]
        if any(x is not None and (not isfinite(x) or x < 0) for x in history):
            raise ValueError(f"Invalid traded value for {asset}.")
        if len(history) < window or None in history:
            unknown += value
            rows[asset] = {"status": "unknown", "days_to_exit": None}
            continue
        capacity = median(cast(Sequence[float], history)) * participation * volume_multiplier
        proceeds = min(value, capacity * horizon_days)
        sellable += proceeds
        rows[asset] = {
            "status": "estimated" if capacity else "zero_capacity",
            "daily_capacity_inr": capacity,
            "days_to_exit": ceil(value / capacity) if capacity else None,
            "sellable_inr": proceeds,
        }
    return {
        "holdings": rows,
        "portfolio_value_inr": total,
        "estimated_sellable_inr": sellable,
        "known_unsold_inr": max(0.0, total - unknown - sellable),
        "unknown_inr": unknown,
        "coverage_fraction": (total - unknown) / total,
    }
