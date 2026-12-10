"""Research access applies reviewed exclusions and verifies the raw snapshot hash."""

import hashlib
import json

import pandas as pd
import yaml

from quantech.config import ROOT
from quantech.data.cache import load_prices
from quantech.fingerprints import text_sha256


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
    repair_path = ROOT / "data/price_repairs.json"
    if repair_path.exists():
        repairs = json.loads(repair_path.read_text())
        if repairs["manifest_sha256"] != text_sha256(ROOT / "data/manifest.json"):
            raise ValueError("Reviewed repairs belong to a different snapshot.")
        for repair in repairs["repairs"]:
            if repair["ticker"] == ticker:
                prices.loc[pd.Timestamp(repair["date"])] = float(repair["price"])
        prices = prices.sort_index()
    return prices.rename(ticker)
