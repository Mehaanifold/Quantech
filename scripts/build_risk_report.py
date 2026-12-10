"""Reproduce a descriptive equal-weight risk report from reviewed cached prices."""

import json
from dataclasses import asdict
from pathlib import Path

import yaml

from quantech.fingerprints import text_sha256
from quantech.data.research import load_research_panel
from quantech.risk.metrics import MetricConfig, benchmark_metrics, risk_metrics
from quantech.risk.portfolio import portfolio_returns

ROOT = Path(__file__).resolve().parents[1]


def main():
    universe = yaml.safe_load((ROOT / "config/universe.yaml").read_text())
    policy = yaml.safe_load((ROOT / "config/data_quality.yaml").read_text())
    assets = [a for a in universe["instruments"] if a not in policy["excluded_return_series"]]
    prices = load_research_panel(assets + [universe["benchmark"]])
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
        "input_hashes": {
            name: text_sha256(ROOT / name)
            for name in ("data/manifest.json", "data/price_repairs.json", "config/data_quality.yaml",
                         "config/calendar_2026.yaml", "config/risk.yaml", "config/universe.yaml",
                         "data/reference_manifest.json")
            if (ROOT / name).exists()
        },
        "purpose": "Descriptive buy-and-hold equal-weight example over longest complete window",
        "manifest_sha256": text_sha256(ROOT / "data/manifest.json"),
        "quality_policy_sha256": text_sha256(ROOT / "config/data_quality.yaml"),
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
