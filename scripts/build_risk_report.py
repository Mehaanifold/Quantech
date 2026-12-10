"""Reproduce a descriptive equal-weight risk report from reviewed cached prices."""

import hashlib
import json
from dataclasses import asdict
from pathlib import Path

import pandas as pd
import yaml

from quantech.data.quality import load_research_prices
from quantech.risk.metrics import MetricConfig, benchmark_metrics, risk_metrics
from quantech.risk.portfolio import portfolio_returns

ROOT = Path(__file__).resolve().parents[1]


def main():
    universe = yaml.safe_load((ROOT / "config/universe.yaml").read_text())
    policy = yaml.safe_load((ROOT / "config/data_quality.yaml").read_text())
    assets = [a for a in universe["instruments"] if a not in policy["excluded_return_series"]]
    benchmark = load_research_prices(universe["benchmark"])
    # Reindex prices before pct_change, preserving missing sessions and exclusions.
    prices = pd.concat([load_research_prices(a) for a in assets] + [benchmark], axis=1, sort=True)
    prices = prices.reindex(benchmark.dropna().index)
    returns = prices.pct_change(fill_method=None)
    valid = returns.notna().all(axis=1)
    groups = valid.ne(valid.shift()).cumsum()
    runs = [part for _, part in returns.groupby(groups) if valid.loc[part.index].all()]
    if not runs:
        raise ValueError("No complete common return window")
    sample = max(runs, key=len)
    weights = dict.fromkeys(assets, 1 / len(assets))
    portfolio = portfolio_returns(sample[assets], weights)
    config = MetricConfig(**yaml.safe_load((ROOT / "config/risk.yaml").read_text()))
    windows = []
    for run in runs:
        if len(run) < 2:
            continue
        run_portfolio = portfolio_returns(run[assets], weights)
        windows.append({
            "start": str(run.index[0].date()), "end": str(run.index[-1].date()),
            "observations": len(run),
            "portfolio": risk_metrics(run_portfolio, config),
            "benchmark_comparison": benchmark_metrics(
                run_portfolio, run[universe["benchmark"]], config),
        })
    result = {
        "purpose": "Descriptive buy-and-hold equal-weight example over longest complete window",
        "manifest_sha256": hashlib.sha256((ROOT / "data/manifest.json").read_bytes()).hexdigest(),
        "quality_policy_sha256": hashlib.sha256((ROOT / "config/data_quality.yaml").read_bytes()).hexdigest(),
        "start": str(sample.index[0].date()), "end": str(sample.index[-1].date()),
        "omitted_return_sessions": len(returns) - len(sample),
        "weights": weights, "config": asdict(config),
        "portfolio": risk_metrics(portfolio, config),
        "benchmark_comparison": benchmark_metrics(portfolio, sample[universe["benchmark"]], config),
        "per_asset": risk_metrics(sample[assets], config),
        "contiguous_window_reports": windows,
        "normal_tail_caveat": "Gaussian estimates can understate heavy tails",
    }
    (ROOT / "artifacts/risk_report.json").write_text(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
