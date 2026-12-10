"""Build quality flags from the frozen cache without fetching or editing prices."""

import hashlib
import json
from pathlib import Path

import yaml

from quantech.data.cache import load_prices

ROOT = Path(__file__).resolve().parents[1]


def main():
    manifest_path = ROOT / "data/manifest.json"
    manifest = json.loads(manifest_path.read_text())
    policy_path = ROOT / "config/data_quality.yaml"
    policy = yaml.safe_load(policy_path.read_text())
    benchmark = load_prices("^NSEI").price.dropna().index
    rows = []
    for ticker, record in manifest["instruments"].items():
        if record["status"] != "ok":
            rows.append({"ticker": ticker, "kind": "unavailable"})
            continue
        path = ROOT / record["path"]
        if hashlib.sha256(path.read_bytes()).hexdigest() != record["sha256"]:
            raise ValueError(f"Snapshot hash mismatch for {ticker}")
        frame = load_prices(ticker)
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
                decision = "quarantine_split_window"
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
    output = {
        "manifest_sha256": hashlib.sha256(manifest_path.read_bytes()).hexdigest(),
        "policy_sha256": hashlib.sha256(policy_path.read_bytes()).hexdigest(),
        "policy": policy, "flags": rows,
        "return_universe_ready": False,
        "unresolved": ["Verified debt/liquid total returns", "Exchange calendar cross-check",
                       "Split-compatible volume and traded-value validation"],
    }
    (ROOT / "artifacts/data_quality.json").write_text(json.dumps(output, indent=2))


if __name__ == "__main__":
    main()
