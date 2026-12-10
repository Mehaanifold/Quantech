"""Deterministic one-period direct price shocks on current INR holdings."""

from collections.abc import Mapping
from math import isclose, isfinite
from typing import TypedDict


class StressResult(TypedDict):
    holding_pnl_inr: dict[str, float | None]
    sector_pnl_inr: dict[str, float]
    mapped_pnl_inr: float
    unknown_inr: float
    portfolio_return: float | None
    post_shock_value_inr: float | None


def sector_crash(
    positions_inr: Mapping[str, float],
    sector_weights: Mapping[str, Mapping[str, float]],
    shocks: Mapping[str, float],
) -> StressResult:
    """Apply decimal sector returns to fully mapped exposures, once per rupee.

    Unshocked sectors have zero assumed return. Omit a holding's mapping
    if it is unknown. Partial coverage yields only a mapped P&L subtotal.
    """
    if not shocks or any(not isfinite(r) or r < -1 for r in shocks.values()):
        raise ValueError("Supply finite sector returns of at least -100%.")
    if any(not isfinite(v) or v < 0 for v in positions_inr.values()):
        raise ValueError("Positions must be finite and long-only.")
    total = sum(positions_inr.values())
    if not isfinite(total) or total <= 0:
        raise ValueError("Portfolio must have positive value.")
    by_sector: dict[str, float] = {}
    by_asset: dict[str, float | None] = {}
    unknown = 0.0
    for asset, value in positions_inr.items():
        if not value:
            continue
        weights = sector_weights.get(asset)
        if weights is None:
            unknown += value
            by_asset[asset] = None
            continue
        if any(not isfinite(w) or w < 0 for w in weights.values()) or not isclose(
            sum(weights.values()), 1.0, rel_tol=0, abs_tol=1e-9
        ):
            raise ValueError(f"Sector weights must be nonnegative and sum to one for {asset}.")
        asset_pnl = 0.0
        for sector, weight in weights.items():
            pnl = value * weight * shocks.get(sector, 0.0)
            asset_pnl += pnl
            by_sector[sector] = by_sector.get(sector, 0.0) + pnl
        by_asset[asset] = asset_pnl
    mapped = sum(by_sector.values())
    return {
        "holding_pnl_inr": by_asset,
        "sector_pnl_inr": by_sector,
        "mapped_pnl_inr": mapped,
        "unknown_inr": unknown,
        "portfolio_return": None if unknown else mapped / total,
        "post_shock_value_inr": None if unknown else total + mapped,
    }


# Illustrative instantaneous shocks. Magnitudes are scenario inputs.
SCENARIOS = {
    "banking_crash": {"banking": -0.30},
    "it_selloff": {"it": -0.25},
    "oil_and_gas_equity_crash": {"oil_and_gas": -0.35},
    "combined_sector_crash": {"banking": -0.30, "it": -0.25, "oil_and_gas": -0.35},
}
