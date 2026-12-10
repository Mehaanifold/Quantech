"""Deterministic structural checks on prices, volume and dated session references."""

import numpy as np
import pandas as pd


def validate_frame(frame: pd.DataFrame, expected: pd.DatetimeIndex) -> dict:
    """Report invalid rows without filling, deleting or repairing input data.

    Provider Close may be split-adjusted. Price × volume is deliberately absent
    until volume units and raw transaction prices have been independently verified.
    """
    required = {"Open", "High", "Low", "Close", "Adj Close", "Volume", "price"}
    missing_columns = sorted(required.difference(frame.columns))
    if missing_columns:
        return {"schema_errors": missing_columns, "structurally_valid": False}
    values = frame[["Open", "High", "Low", "Close", "Adj Close", "price"]].astype(float)
    finite = np.isfinite(values).all(axis=1)
    positive = values.gt(0).all(axis=1)
    ohlc = (frame.High >= frame[["Open", "Close", "Low"]].max(axis=1)) & (
        frame.Low <= frame[["Open", "Close", "High"]].min(axis=1))
    volume = frame.Volume.to_numpy(dtype=float)
    invalid_volume = ~np.isfinite(volume) | (volume < 0) | (volume != np.floor(volume))
    invalid_price = ~finite | ~positive | ~ohlc
    def dates(index: pd.DatetimeIndex) -> list[str]:
        return [str(x.date()) for x in index]
    return {
        "schema_errors": [],
        "duplicate_dates": dates(frame.index[frame.index.duplicated()]),
        "ordered": frame.index.is_monotonic_increasing,
        "invalid_price_dates": dates(frame.index[invalid_price]),
        "invalid_volume_dates": dates(frame.index[invalid_volume]),
        "zero_volume_dates": dates(frame.index[frame.Volume.eq(0)]),
        "missing_expected_dates": dates(expected.difference(frame.index)),
        "unexpected_dates": dates(frame.index.difference(expected)),
        "structurally_valid": bool(not frame.index.has_duplicates
                                   and frame.index.is_monotonic_increasing
                                   and not invalid_price.any() and not invalid_volume.any()),
    }


def nse_2026_sessions(end: str, calendar: dict) -> pd.DatetimeIndex:
    """Apply the committed NSE holiday circular, amendment and special sessions."""
    weekdays = pd.bdate_range("2026-01-01", min(end, "2026-12-31"))
    holidays = pd.to_datetime(calendar["holidays"])
    special = pd.to_datetime(calendar["special_sessions"])
    result = weekdays.difference(holidays).union(special)
    return result[(result >= "2026-01-01") & (result <= end)].sort_values()
