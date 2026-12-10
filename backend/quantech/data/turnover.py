"""Load official INR turnover over the explicitly verified reference window."""

import hashlib
import json

import pandas as pd

from quantech.fingerprints import text_sha256
from quantech.config import ROOT


def load_verified_traded_values(ticker: str, as_of: str, window: int = 20) -> pd.Series:
    """Require complete dated official observations; fail outside verified coverage."""
    if type(window) is not int or window < 1:
        raise ValueError("Window must be a positive integer.")
    reference = json.loads((ROOT / "data/reference_manifest.json").read_text())
    if reference["manifest_sha256"] != text_sha256(ROOT / "data/manifest.json"):
        raise ValueError("Reference verification belongs to a different snapshot.")
    cutoff = pd.Timestamp(as_of)
    expected = pd.to_datetime(reference["latest_window"])
    expected = expected[expected <= cutoff][-window:]
    if len(expected) != window or expected[-1] != cutoff:
        raise ValueError("Requested sessions lie outside the verified turnover window.")
    rows = {r["date"]: r for r in reference["comparisons"] if r["ticker"] == ticker}
    values = []
    for session in expected:
        key = str(session.date())
        row = rows.get(key)
        sources = [r for r in reference["sources"] if r["date"] == key and r["status"] == "ok"]
        if row is None or len(sources) != 1:
            raise ValueError("Official turnover coverage is incomplete.")
        source = sources[0]
        if hashlib.sha256((ROOT / source["path"]).read_bytes()).hexdigest() != source["sha256"]:
            raise ValueError("Official source hash mismatch.")
        values.append(row["official_turnover_inr"])
    return pd.Series(values, index=expected, name=ticker, dtype=float)
