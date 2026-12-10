"""Build quality flags from the frozen cache without fetching or editing prices."""

import hashlib
import json
from pathlib import Path

import yaml
import exchange_calendars as xc

from quantech.fingerprints import text_sha256
from quantech.data.cache import load_prices
from quantech.data.validation import nse_2026_sessions, validate_frame
from quantech.data.research import load_research_panel

ROOT = Path(__file__).resolve().parents[1]


def main():
    manifest_path = ROOT / "data/manifest.json"
    manifest = json.loads(manifest_path.read_text())
    policy_path = ROOT / "config/data_quality.yaml"
    policy = yaml.safe_load(policy_path.read_text())
    benchmark = load_prices("^NSEI").price.dropna().index
    calendar = yaml.safe_load((ROOT / "config/calendar_2026.yaml").read_text())
    end = str(benchmark[-1].date())
    expected_2026 = nse_2026_sessions(end, calendar)
    bse_reference = xc.get_calendar("XBOM", start="2010-01-01", end=end).sessions
    structures = {}
    rows = []
    for ticker, record in manifest["instruments"].items():
        if record["status"] != "ok":
            rows.append({"ticker": ticker, "kind": "unavailable"})
            continue
        path = ROOT / record["path"]
        if hashlib.sha256(path.read_bytes()).hexdigest() != record["sha256"]:
            raise ValueError(f"Snapshot hash mismatch for {ticker}")
        frame = load_prices(ticker)
        structures[ticker] = validate_frame(frame, bse_reference)
        structures[ticker]["nse_2026"] = validate_frame(
            frame.loc["2026-01-01":end], expected_2026)
        prices = frame.price
        returns = prices.pct_change(fill_method=None)
        for session, value in returns[returns.abs() > 0.2].items():
            decision = "review_required"
            if ticker == "^INDIAVIX":
                decision = "retain_indicator_jump"
            elif (ticker, str(session.date())) in (
                ("INFY.NS", "2013-04-12"), ("SBIN.NS", "2017-10-25"),
            ):
                decision = "retain_documented_market_event"
            elif ticker == "GOLDBEES.NS":
                decision = "official_split_window_correction"
            rows.append({"ticker": ticker, "date": str(session.date()),
                         "kind": "large_return", "value": float(value), "decision": decision})
        flat = prices.diff().eq(0)
        # Report each maximal stale run once, with the initial price session.
        groups = flat.ne(flat.shift()).cumsum()
        for _, run in flat.groupby(groups):
            if bool(run.iloc[0]) and len(run) > 5:
                start = frame.index[frame.index.get_loc(run.index[0]) - 1]
                rows.append({"ticker": ticker, "kind": "stale_run",
                             "start": str(start.date()), "end": str(run.index[-1].date()),
                             "unchanged_sessions": len(run),
                             "decision": "distribution_review" if ticker == "LIQUIDBEES.NS" else "review_required"})
        valid = prices.notna() & prices.gt(0)
        missing = benchmark[~benchmark.isin(frame.index[valid])]
        extra = frame.index[~frame.index.isin(benchmark)]
        rows.append({"ticker": ticker, "kind": "coverage",
                     "missing_benchmark_dates": [str(x.date()) for x in missing],
                     "extra_provider_dates": [str(x.date()) for x in extra],
                     "nonpositive_volume_sessions": int(frame.Volume.fillna(0).le(0).sum()),
                     "volume_verified_for_liquidity": False})
    current_missing = expected_2026.difference(benchmark)
    current_extra = benchmark[benchmark >= "2026-01-01"].difference(expected_2026)
    reference_path = ROOT / "data/reference_manifest.json"
    reference = json.loads(reference_path.read_text()) if reference_path.exists() else {}
    confirmed_sessions = [r["date"] for r in reference.get("sources", []) if r["status"] == "ok"]
    source_failures = [{"date": r["date"], "error": r.get("error")}
                       for r in reference.get("sources", []) if r["status"] != "ok"]
    verified_windows = {}
    for ticker in manifest["instruments"]:
        observed = [r for r in reference.get("comparisons", [])
                    if r["ticker"] == ticker and r["date"] in reference.get("latest_window", [])]
        verified_windows[ticker] = (
            len(observed) == 20 and len({r["date"] for r in observed}) == 20
            and all(r["official_turnover_inr"] >= 0 for r in observed)
            and reference.get("manifest_sha256") == text_sha256(manifest_path))
    checks = [
        {"name": "Snapshot hashes", "status": "passed",
         "detail": "All cached instrument hashes match the manifest."},
        {"name": "Price and volume structure", "status": "flagged",
         "detail": "Row-level OHLC, missing/nonpositive prices, duplicate dates and nonfinite/negative/fractional volumes checked. See instrument_checks."},
        {"name": "NSE 2026 sessions", "status": "passed" if not len(current_missing) and not len(current_extra) else "flagged",
         "detail": f"Benchmark misses {len(current_missing)} circular-based sessions and has {len(current_extra)} unexpected sessions. Includes election amendment, Budget Sunday and Muhurat session."},
        {"name": "Historical calendar cross-check", "status": "flagged",
         "detail": f"XBOM secondary reference differs from benchmark on {len(bse_reference.difference(benchmark))} missing and {len(benchmark.difference(bse_reference))} extra sessions. Historical NSE-specific adjudication remains open."},
        {"name": "Corporate actions", "status": "flagged",
         "detail": "Gold split-window closes corrected from four official NSE daily files. Daily Liquid BeES distributions remain unresolved; the instrument is excluded from return analysis."},
        {"name": "Executable liquidity turnover", "status": "passed" if any(verified_windows.values()) else "blocked",
         "detail": f"Official INR turnover available over the latest 20-session reference window for {sum(verified_windows.values())} instruments. Earlier split-adjusted provider volume remains unsuitable for raw INR turnover."},
    ]
    repairs_path = ROOT / "data/price_repairs.json"
    if repairs_path.exists():
        eligible = [t for t in manifest["instruments"]
                    if not t.startswith("^") and t not in policy["excluded_return_series"]]
        panel = load_research_panel(eligible + ["^NSEI", "^INDIAVIX"])
        complete = len(panel) >= 253 and not panel.tail(253).isna().any(axis=None)
        repairs = json.loads(repairs_path.read_text())
        checks.append({
            "name": "Latest reviewed feature prices", "status": "passed" if complete else "flagged",
            "detail": f"{len(repairs['repairs'])} source-reconciled recent prices. Latest 253-session price window through {panel.index[-1].date()} is "
                      + ("complete." if complete else "incomplete."),
        })
    output = {
        "input_hashes": {
            name: text_sha256(ROOT / name)
            for name in ("data/manifest.json", "data/price_repairs.json", "config/data_quality.yaml",
                         "config/calendar_2026.yaml", "data/reference_manifest.json")
            if (ROOT / name).exists()
        },
        "manifest_sha256": text_sha256(manifest_path),
        "policy_sha256": text_sha256(policy_path),
        "policy": policy, "flags": rows,
        "checks": checks, "instrument_checks": structures,
        "verified_turnover_windows": verified_windows,
        "official_confirmed_sessions": confirmed_sessions,
        "reference_source_failures": source_failures,
        "calendar_2026": {"source": calendar, "missing_benchmark_dates": current_missing.strftime("%Y-%m-%d").tolist(),
                          "unexpected_benchmark_dates": current_extra.strftime("%Y-%m-%d").tolist()},
        "historical_calendar": {"reference": "exchange_calendars XBOM (secondary BSE reference)",
                                "missing_benchmark_dates": bse_reference.difference(benchmark).strftime("%Y-%m-%d").tolist(),
                                "extra_benchmark_dates": benchmark.difference(bse_reference).strftime("%Y-%m-%d").tolist()},
        "return_universe_ready": False,
        "unresolved": ["Verified debt/liquid total returns", "Historical NSE session discrepancy adjudication",
                       "Historical turnover outside the verified reference window"],
    }
    (ROOT / "artifacts/data_quality.json").write_text(json.dumps(output, indent=2))


if __name__ == "__main__":
    main()
