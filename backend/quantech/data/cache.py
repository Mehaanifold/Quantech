"""Offline price reads. Network access belongs exclusively in refresh scripts."""

import pandas as pd

from quantech.config import ROOT


def load_prices(ticker: str) -> pd.DataFrame:
    """Return an audited snapshot; fail explicitly when unavailable."""
    import json

    manifest = json.loads((ROOT / "data/manifest.json").read_text())
    record = manifest["instruments"].get(ticker)
    if not record or record["status"] != "ok":
        raise ValueError(f"No successful cached snapshot for {ticker}")
    return pd.read_parquet(ROOT / record["path"])
