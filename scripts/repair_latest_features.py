"""Reconcile explicit missing recent prices against official NSE daily files.

Raw caches stay immutable. Adjusted equity repairs use the previous provider
factor only when the next available factor confirms continuity within 1e-6.
"""

import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
import requests

from quantech.data.cache import load_prices
from quantech.fingerprints import text_sha256

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    reference = json.loads((ROOT / "data/reference_manifest.json").read_text())
    sources = []
    records = []
    for day in ("2026-01-01", "2026-02-01", "2026-11-08"):
        session = pd.Timestamp(day)
        name = "ind_close_all_" + session.strftime("%d%m%Y") + ".csv"
        url = "https://archives.nseindia.com/content/indices/" + name
        path = ROOT / "data/reference" / name
        if not path.exists():
            response = requests.get(url, timeout=20)
            response.raise_for_status()
            path.write_bytes(response.content)
        frame = pd.read_csv(path)
        if not pd.to_datetime(frame["Index Date"], dayfirst=True).eq(session).all():
            raise ValueError("Official index response date differs from requested session.")
        sources.append({"path": path.relative_to(ROOT).as_posix(), "source": url,
                        "sha256": hashlib.sha256(path.read_bytes()).hexdigest()})
        for ticker, name in (("^NSEI", "Nifty 50"), ("^INDIAVIX", "India VIX")):
            current = load_prices(ticker)["price"]
            if session in current.index and pd.notna(current.loc[session]):
                continue
            value = frame.loc[frame["Index Name"] == name, "Closing Index Value"]
            if len(value) != 1 or not np.isfinite(float(value.iloc[0])) or float(value.iloc[0]) <= 0:
                raise ValueError("Missing or invalid official index close.")
            records.append({"ticker": ticker, "date": day, "price": float(value.iloc[0]),
                            "method": "official_index_close", "source_path": sources[-1]["path"]})
    for day in ("2026-02-01", "2026-11-08", "2026-12-09"):
        source = next(r for r in reference["sources"] if r["date"] == day and r["status"] == "ok")
        payload = (ROOT / source["path"]).read_bytes()
        if hashlib.sha256(payload).hexdigest() != source["sha256"]:
            raise ValueError("Official equity source hash mismatch.")
        sources.append(source)
        for comparison in reference["comparisons"]:
            if comparison["date"] != day or comparison["ticker"] == "LIQUIDBEES.NS":
                continue
            ticker = comparison["ticker"]
            cached = load_prices(ticker)
            session = pd.Timestamp(day)
            if session in cached.index and pd.notna(cached.loc[session, "price"]):
                continue
            ratios = (cached["Adj Close"] / cached["Close"]).dropna()
            previous = ratios.loc[ratios.index < session]
            following = ratios.loc[ratios.index > session]
            factor = float(previous.iloc[-1])
            if not np.isfinite(factor) or factor <= 0:
                raise ValueError("Invalid adjustment factor.")
            if len(following) and not np.isclose(factor, following.iloc[0], rtol=1e-6):
                raise ValueError("Adjustment discontinuity requires separate corporate-action review.")
            if not len(following) and ticker != "GOLDBEES.NS":
                raise ValueError("Latest equity repair needs adjustment-factor verification.")
            # Gold ETF has identical adjusted and close series and a verified
            # adjacent factor of one. Use the actual official closing price.
            if ticker == "GOLDBEES.NS" and not np.isclose(factor, 1):
                raise ValueError("Gold adjustment requires additional review.")
            records.append({
                "ticker": ticker, "date": day, "price": comparison["official_close"] * factor,
                "official_close": comparison["official_close"], "adjustment_factor": factor,
                "factor_date": str(previous.index[-1].date()),
                "factor_check_date": str(following.index[0].date()) if len(following) else None,
                "method": "official_equity_close_times_verified_provider_factor",
                "source_path": source["path"],
            })
    result = {"manifest_sha256": text_sha256(ROOT / "data/manifest.json"),
              "sources": sources, "repairs": records,
              "policy": "Retrospective source reconciliation. Raw snapshots remain unchanged."}
    path = ROOT / "data/price_repairs.json"
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(result, indent=2, allow_nan=False))
    temporary.replace(path)
    print("Verified recent price repairs", len(records))


if __name__ == "__main__":
    main()
