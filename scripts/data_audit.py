"""Explicit network refresh with CSV fallback, hashed cache and availability report.

Run from the repository root. Yahoo's end date is exclusive. Never fill prices.
Fallback CSVs in data/imports/<ticker>.csv require Date, Close, Adj Close, Volume
(Adj Close may be omitted for indices). CSV provenance must be supplied in the
matching <ticker>.json with source and price_convention fields.
"""

import hashlib
import json
from importlib.metadata import version
from datetime import datetime, timezone
from pathlib import Path

from quantech.fingerprints import text_sha256

import pandas as pd
import yaml
import yfinance as yf

ROOT = Path(__file__).resolve().parents[1]


def main():
    config = yaml.safe_load((ROOT / "config/universe.yaml").read_text())
    indices = config["indices"]
    records, frames = {}, {}
    cache = ROOT / "data/cache"
    cache.mkdir(parents=True, exist_ok=True)
    for ticker in indices + config["instruments"]:
        record = {"status": "unavailable", "source": "Yahoo Finance via yfinance"}
        try:
            frame = yf.download(
                ticker, start=config["start"], end=config["end"],
                auto_adjust=False, multi_level_index=False, progress=False, timeout=15,
            )
            if frame is None or frame.empty:
                raise ValueError("Provider returned no rows")
        except Exception as exc:
            record["primary_error"] = str(exc)
            local = ROOT / "data/imports" / f"{ticker}.csv"
            provenance = local.with_suffix(".json")
            if not local.exists() or not provenance.exists():
                record["error"] = "Primary unavailable and no provenance-backed CSV fallback"
                records[ticker] = record
                continue
            try:
                metadata = json.loads(provenance.read_text())
                if not metadata.get("source") or not metadata.get("price_convention"):
                    raise ValueError("Fallback requires source and price_convention")
                frame = pd.read_csv(local, index_col="Date", parse_dates=True)
                record.update(metadata)
            except Exception as fallback_error:
                record["error"] = f"Invalid fallback: {fallback_error}"
                records[ticker] = record
                continue
        try:
            column = "Close" if ticker in indices else "Adj Close"
            frame.index = pd.DatetimeIndex(frame.index).tz_localize(None).normalize()
            prices = frame[column]
            if frame.index.has_duplicates or not frame.index.is_monotonic_increasing:
                raise ValueError("Duplicate or unsorted session dates")
            valid = prices.notna() & (prices > 0)
            if not valid.any():
                raise ValueError("No valid prices")
            frame["price"] = prices
            path = cache / f"{ticker}.parquet"
            temporary = path.with_suffix(".tmp")
            frame.to_parquet(temporary)
            temporary.replace(path)
            record.update(
                status="ok", path=path.relative_to(ROOT).as_posix(),
                sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                first_date=str(frame.index[valid][0].date()),
                last_date=str(frame.index[valid][-1].date()),
                rows=len(frame), invalid_price_rows=int((~valid).sum()),
                outlier_returns=int((prices.pct_change(fill_method=None).abs() > 0.2).sum()),
                stale_sessions=int((prices.diff().eq(0).rolling(6).sum() == 6).sum()),
                price_convention=record.get("price_convention",
                    "price index level" if ticker in indices else "provider adjusted close"),
                volume_nonzero_fraction=float((frame["Volume"].fillna(0) > 0).mean()),
                liquidity_volume_usable=ticker not in indices,
            )
            frames[ticker] = frame.loc[valid, "price"]
        except Exception as exc:
            record["status"] = "unavailable"
            record["error"] = str(exc)
        records[ticker] = record
        print(ticker, record["status"], flush=True)
    benchmark = frames.get(config["benchmark"])
    for ticker, prices in frames.items():
        if benchmark is not None:
            expected = benchmark.index
            records[ticker]["missing_benchmark_sessions"] = int((~expected.isin(prices.index)).sum())
            records[ticker]["missing_ratio"] = float((~expected.isin(prices.index)).mean())
    common = pd.concat(frames, axis=1, sort=True).dropna() if frames else pd.DataFrame()
    years = (common.index[-1] - common.index[0]).days / 365.25 if len(common) else 0
    report = {
        "adapter_version": "0.1.0",
        "yfinance_version": version("yfinance"),
        "universe_config_sha256": text_sha256(ROOT / "config/universe.yaml"),
        "fetched_at_utc": datetime.now(timezone.utc).isoformat(),
        "requested_start": config["start"], "end_exclusive": config["end"],
        "instruments": records, "successful": len(frames),
        "common_sessions_available_series": len(common),
        "common_calendar_years": years,
        "universe_ready": len(frames) == len(records) and years >= 8,
        "calendar_reference": "Observed NIFTY 50 sessions; exchange-calendar verification pending",
    }
    (ROOT / "artifacts").mkdir(exist_ok=True)
    for path in ("data/manifest.json", "artifacts/data_audit.json"):
        destination = ROOT / path
        temporary = destination.with_suffix(".tmp")
        temporary.write_text(json.dumps(report, indent=2))
        temporary.replace(destination)
    lines = [
        "# Data availability audit", "",
        f"Fetched UTC {report['fetched_at_utc']}. Requested {config['start']} through "
        f"{config['end']} exclusive.", "",
        f"Successful series {len(frames)}/{len(records)}. Common history across available "
        f"series {years:.2f} years, {len(common)} sessions. Universe ready {report['universe_ready']}.",
        "", "| Instrument | Status | First | Last | Rows | Missing ratio |",
        "|---|---|---|---|---|---|",
    ]
    for ticker, r in records.items():
        lines.append(f"| {ticker} | {r['status']} | {r.get('first_date', '—')} | "
                     f"{r.get('last_date', '—')} | {r.get('rows', 0)} | {r.get('missing_ratio', '—')} |")
    lines += ["", "## Interpretation", "",
        "Missing sessions are measured against observed NIFTY 50 dates over the entire "
        "requested benchmark history, including dates before an instrument's inception. "
        "Exchange holiday verification remains a later data-engine check. Common history "
        "covers successful series only. Final universe selection requires all required series.",
        "", "Index levels exclude dividends. Provider adjusted prices require corporate-action "
        "review before model training. Index volumes cannot estimate executable liquidity. "
        "ETF/share volume is provisional until split compatibility and turnover units are checked. "
        "Six consecutive flat returns trigger a stale-price flag. Outliers are review flags.",
        "", "Cached snapshots and provenance-backed CSV imports provide offline operation. "
        "Independent live fallback integration remains pending. Never redistribute provider "
        "data without checking its usage terms.",
        "", "Sources used by the audit adapter",
        "- https://ranaroussi.github.io/yfinance/reference/api/yfinance.download.html",
        "- https://www.niftyindices.com/reports/historical-data"]
    (ROOT / "docs/DATA_AUDIT.md").write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    main()
