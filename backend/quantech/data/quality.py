"""Research access applies reviewed exclusions and verifies the raw snapshot hash."""

import hashlib
import json

import pandas as pd
import yaml

from quantech.config import ROOT
from quantech.data.cache import load_prices


def load_research_prices(ticker: str) -> pd.Series:
    """Return reviewed prices with quarantined sessions missing; never impute.

    Compute returns before removing missing rows so gaps cannot become one-day
    returns. Distribution-dependent excluded instruments raise explicitly.
    """
    policy = yaml.safe_load((ROOT / "config/data_quality.yaml").read_text())
    reason = policy["excluded_return_series"].get(ticker)
    if reason:
        raise ValueError(f"{ticker} excluded from return analysis: {reason}")
    manifest = json.loads((ROOT / "data/manifest.json").read_text())
    record = manifest["instruments"].get(ticker)
    if not record or record["status"] != "ok":
        raise ValueError(f"No successful cached snapshot for {ticker}")
    digest = hashlib.sha256((ROOT / record["path"]).read_bytes()).hexdigest()
    if digest != record["sha256"]:
        raise ValueError(f"Snapshot hash mismatch for {ticker}")
    prices = load_prices(ticker)["price"].copy()
    quarantined = pd.to_datetime(policy["quarantined_prices"].get(ticker, []))
    prices.loc[prices.index.intersection(quarantined)] = float("nan")
    for session, value in policy.get("price_overrides", {}).get(ticker, {}).items():
        date = pd.Timestamp(session)
        if date in prices.index:
            prices.loc[date] = float(value)
    return prices.rename(ticker)
