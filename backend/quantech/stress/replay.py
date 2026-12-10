"""Exact cached-event repricing of the current weight mix with drift."""

from typing import Any

import numpy as np
import pandas as pd

from quantech.risk.metrics import risk_metrics


def replay(prices: pd.DataFrame, positions: dict[str, float], start: str, end: str,
           as_of: str) -> dict[str, Any]:
    start_date, end_date = pd.Timestamp(start), pd.Timestamp(end)
    base: dict[str, Any] = {"start": start, "end": end, "status": "unavailable", "reason": None,
                           "observations": 0, "portfolio_return": None, "pnl_inr": None,
                           "post_value_inr": None, "benchmark_return": None, "holding_pnl_inr": {},
                           "repriced_positions_inr": {}, "path": [], "metrics": None}
    assets = sorted(positions)
    unknown = sorted(set(assets).difference(prices.columns))
    if unknown:
        return {**base, "reason": "No verified replay prices for: " + ", ".join(unknown)}
    if end_date > pd.Timestamp(as_of):
        return {**base, "reason": "This event ends after the portfolio valuation date."}
    if start_date not in prices.index or end_date not in prices.index:
        return {**base, "reason": "Exact event endpoints are outside the reviewed price calendar."}
    selected = prices.loc[start_date:end_date, assets + ["^NSEI"]]
    if len(selected) < 2 or not np.isfinite(selected.to_numpy()).all() or (selected <= 0).any().any():
        return {**base, "reason": "Missing or invalid prices interrupt this exact event window; no dates were filled or dropped."}
    capital = float(sum(positions.values()))
    ratios = selected[assets] / selected[assets].iloc[0]
    amounts = ratios.mul(pd.Series(positions))
    nav = amounts.sum(axis=1)
    benchmark = selected["^NSEI"] / selected["^NSEI"].iloc[0]
    returns = nav.pct_change(fill_method=None).iloc[1:]
    contributions = {asset: float(amounts[asset].iloc[-1] - positions[asset]) for asset in assets}
    return {**base, "status": "available", "observations": len(returns),
            "portfolio_return": float(nav.iloc[-1] / capital - 1), "pnl_inr": float(nav.iloc[-1] - capital),
            "post_value_inr": float(nav.iloc[-1]), "benchmark_return": float(benchmark.iloc[-1] - 1),
            "holding_pnl_inr": contributions,
            "repriced_positions_inr": {asset: float(amounts[asset].iloc[-1]) for asset in assets},
            "path": [{"date": str(date.date()), "value_inr": float(nav.loc[date]),
                      "benchmark_growth": float(benchmark.loc[date] * 100), "growth": float(nav.loc[date] / capital * 100)}
                     for date in selected.index], "metrics": risk_metrics(returns)}
