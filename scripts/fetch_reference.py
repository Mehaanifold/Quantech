"""Explicit NSE turnover verification refresh. Raw source responses remain local."""

import hashlib
import io
import json
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import requests
import yaml
import exchange_calendars as xc

from quantech.fingerprints import text_sha256
from quantech.data.cache import load_prices
from quantech.data.validation import nse_2026_sessions

ROOT = Path(__file__).resolve().parents[1]


def fetch_day(session: pd.Timestamp) -> dict:
    folder = ROOT / "data/reference"
    folder.mkdir(exist_ok=True)
    date = session.strftime("%Y-%m-%d")
    if session.year < 2020:
        name = "cm" + session.strftime("%d%b%Y").upper() + "bhav.csv.zip"
        url = "https://archives.nseindia.com/content/historical/EQUITIES/" + session.strftime("%Y/%b/").upper() + name
    else:
        name = "sec_bhavdata_full_" + session.strftime("%d%m%Y") + ".csv"
        url = "https://archives.nseindia.com/products/content/" + name
    path = folder / name
    try:
        if not path.exists():
            response = requests.get(url, timeout=20)
            response.raise_for_status()
            payload = response.content
        else:
            payload = path.read_bytes()
        if name.endswith(".zip"):
            with zipfile.ZipFile(io.BytesIO(payload)) as archive:
                frame = pd.read_csv(archive.open(archive.namelist()[0]))
        else:
            frame = pd.read_csv(io.BytesIO(payload))
        frame.columns = frame.columns.str.strip()
        frame["SYMBOL"] = frame.SYMBOL.str.strip()
        frame["SERIES"] = frame.SERIES.str.strip()
        date_column = "TIMESTAMP" if "TIMESTAMP" in frame else "DATE1"
        if not (pd.to_datetime(frame[date_column].str.strip(), format="mixed").dt.normalize() == session).all():
            raise ValueError("Response trading date differs from requested date")
        path.write_bytes(payload)
        return {"date": date, "source": url, "path": path.relative_to(ROOT).as_posix(),
                "sha256": hashlib.sha256(payload).hexdigest(), "status": "ok"}
    except (requests.RequestException, ValueError, KeyError, zipfile.BadZipFile) as exc:
        return {"date": date, "source": url, "status": "unavailable", "error": str(exc)}


def main():
    calendar = yaml.safe_load((ROOT / "config/calendar_2026.yaml").read_text())
    manifest = json.loads((ROOT / "data/manifest.json").read_text())
    universe = yaml.safe_load((ROOT / "config/universe.yaml").read_text())
    end = min(manifest["instruments"][t]["last_date"] for t in universe["instruments"])
    sessions = nse_2026_sessions(end, calendar)[-20:]
    dates = list(sessions) + list(pd.to_datetime(["2019-12-18", "2019-12-19", "2019-12-20", "2019-12-23"]))
    benchmark = load_prices("^NSEI").price.dropna().index
    secondary = xc.get_calendar("XBOM", start=str(benchmark[0].date()), end=end).sessions
    dates += list(secondary.difference(benchmark)) + list(benchmark.difference(secondary))
    dates += list(nse_2026_sessions(end, calendar).difference(benchmark))
    dates = sorted(set(dates))
    with ThreadPoolExecutor(max_workers=4) as pool:
        records = list(pool.map(fetch_day, dates))
    universe = yaml.safe_load((ROOT / "config/universe.yaml").read_text())
    comparisons = []
    for record in records:
        if record["status"] != "ok":
            continue
        path = ROOT / record["path"]
        frame = pd.read_csv(path, compression="zip" if path.suffix == ".zip" else None)
        frame.columns = frame.columns.str.strip()
        frame["SYMBOL"] = frame.SYMBOL.str.strip()
        frame["SERIES"] = frame.SERIES.str.strip()
        old = "TOTTRDQTY" in frame
        for ticker in universe["instruments"]:
            rows = frame[(frame.SYMBOL == ticker.removesuffix(".NS")) & (frame.SERIES == "EQ")]
            if len(rows) != 1:
                continue
            row = rows.iloc[0]
            quantity = float(row["TOTTRDQTY" if old else "TTL_TRD_QNTY"])
            turnover = float(row["TOTTRDVAL"] if old else row["TURNOVER_LACS"] * 100000)
            close = float(row["CLOSE" if old else "CLOSE_PRICE"])
            source = load_prices(ticker)
            session = pd.Timestamp(record["date"])
            cached = source.loc[session] if session in source.index else None
            comparisons.append({
                "ticker": ticker, "date": record["date"], "official_volume": quantity,
                "official_turnover_inr": turnover, "official_close": close,
                "provider_volume_matches": bool(cached is not None and cached.Volume == quantity),
                "provider_close_ratio": None if cached is None or pd.isna(cached.Close) else float(cached.Close / close),
            })
    report = {"fetched_at_utc": datetime.now(timezone.utc).isoformat(),
              "manifest_sha256": text_sha256(ROOT / "data/manifest.json"),
              "sources": records, "comparisons": comparisons,
              "latest_window": sessions.strftime("%Y-%m-%d").tolist()}
    (ROOT / "data/reference_manifest.json").write_text(json.dumps(report, indent=2, allow_nan=False))
    print("Official daily files", sum(r["status"] == "ok" for r in records), "/", len(records))


if __name__ == "__main__":
    main()
