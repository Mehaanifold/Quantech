"""Build independent common-window strategy reports without stitching gaps."""

from typing import Any

import numpy as np
import pandas as pd

from quantech.backtest.engine import evaluation_windows, run_strategy, eligible_training
from quantech.backtest.statistics import bootstrap_intervals, rolling_capm
from quantech.backtest.strategies import HistoricalDecisions
from quantech.risk.metrics import benchmark_metrics, risk_metrics

STRATEGIES = {"original": "Original equal-weight holdings · buy and hold",
              "equal_weight": "Equal weight · periodic",
              "hrp": "HRP · constrained/projected when needed",
              "minimum_variance": "Minimum variance · constrained",
              "counterfactual": "Counterfactual · purged historical models",
              "benchmark": "NIFTY 50 · price index"}


def build_report(prices: pd.DataFrame, assets: list[str], dataset: pd.DataFrame,
                 sectors: np.ndarray, config: dict[str, Any]) -> dict[str, Any]:
    returns = prices[assets].pct_change(fill_method=None)
    benchmark = prices["^NSEI"].pct_change(fill_method=None)
    vix = prices["^INDIAVIX"]
    windows, coverage = evaluation_windows(pd.concat([returns, benchmark], axis=1), vix,
                                             config["warmup_sessions"], config["minimum_test_sessions"])
    historical = HistoricalDecisions(returns, benchmark, vix, dataset, sectors, config)
    episodes = []
    initial = np.full(len(assets), 1 / len(assets))
    for dates in windows:
        train = eligible_training(dataset, prices.index, dates[0], config["embargo_sessions"])
        if (train.empty or prices.index.get_loc(train.date.max()) - prices.index.get_loc(train.date.min())
                < config["minimum_training_span"]):
            entry = next(c for c in coverage if c["end"] == str(dates[-1].date()))
            entry.update(included=False, reason="insufficient matured purged training history")
            continue
        print("Backtesting", str(dates[0].date()), "through", str(dates[-1].date()), flush=True)
        benchmark_window = benchmark.loc[dates].iloc[1:]
        results = []
        matrix = []
        for method, label in STRATEGIES.items():
            if method == "benchmark":
                result = run_strategy(benchmark.loc[dates].to_frame(), np.ones(1),
                                      lambda date, weights: historical.decide("original", date, weights),
                                      capital=config["initial_capital_inr"], cost_bps=0)
            else:
                result = run_strategy(returns.loc[dates], initial,
                                      lambda date, weights, method=method: historical.decide(method, date, weights),
                                      rebalance_sessions=config["rebalance_sessions"], cost_bps=config["cost_bps"],
                                      capital=config["initial_capital_inr"], max_turnover=config["max_turnover"])
            series = pd.Series([p["net_return"] for p in result["path"][1:]], index=dates[1:])
            rolling = rolling_capm(series, benchmark_window, config["rolling_sessions"])
            result["path"][0].update(rolling_beta=None, rolling_alpha=None)
            for point, (_, row) in zip(result["path"][1:], rolling.iterrows(), strict=True):
                point.update({k: float(v) if pd.notna(v) else None for k, v in row.items()})
            total_turnover = sum(e["turnover"] for e in result["events"])
            total_cost = sum(e["cost_inr"] for e in result["events"])
            results.append({"strategy": method, "label": label, **result,
                            "metrics": risk_metrics(series), "benchmark_metrics": benchmark_metrics(series, benchmark_window),
                            "total_turnover": total_turnover,
                            "annualized_turnover": total_turnover * 252 / len(series),
                            "total_cost_inr": total_cost,
                            "executed_rebalances": sum(e["turnover"] > 1e-9 for e in result["events"]),
                            "held_or_failed_decisions": sum(e["status"] in ("no_feasible_allocation", "search_failed", "execution_turnover_rejected")
                                                            for e in result["events"])})
            matrix.append(series.to_numpy())
        intervals = bootstrap_intervals(np.array(matrix).T, config["bootstrap_samples"],
                                        config["bootstrap_block_sessions"], config["seed"])
        for result, interval in zip(results, intervals, strict=True):
            result["intervals_95"] = interval
        episodes.append({"id": f"window-{len(episodes) + 1}", "valuation_date": str(dates[0].date()),
                         "start": str(dates[1].date()), "end": str(dates[-1].date()), "observations": len(dates) - 1,
                         "effective_blocks": len(benchmark_window) / config["bootstrap_block_sessions"],
                         "results": results})
    if not episodes:
        raise ValueError("No common out-of-sample windows survive the protocol.")
    return {"version": config["version"], "config": config, "assets": assets,
            "initial_weights": dict(zip(assets, initial.tolist(), strict=True)),
            "coverage": coverage, "episodes": episodes,
            "missing_return_sessions": int(pd.concat([returns, benchmark], axis=1).isna().any(axis=1).sum()),
            "as_of": str(prices.index[-1].date()), "assumptions": [
                "Retrospective temporal out-of-sample research. Protocol was fixed after earlier classifier development; these windows are not an untouched final holdout.",
                "The reviewed current equity/gold universe, adjusted-price histories and 2026 sector groups are applied retrospectively. Survivorship, revised data and static sector-map bias remain.",
                "Each window restarts at equal weights and INR 1,000,000. Gaps restart the 252-session warm-up. Windows are reported separately and are never compounded across gaps.",
                "Signals use only information through the valuation close. Old holdings earn the next close-to-close return before the new target executes at that next close.",
                "Holdings drift between fills. Costs equal pre-fee NAV times half the absolute net weight change times 15 bps. Fees reduce NAV pro rata. Initial establishment and terminal liquidation are excluded for all portfolios.",
                "Execution turnover above the 30% limit rejects the whole order. Infeasible or failed searches hold existing positions. Optimizer caps and volatility ceilings are assessed at signal time; subsequent market drift can breach them.",
                "Equal weight is an unconstrained allocation reference subject to execution turnover and fees. HRP/minimum variance use the Medium profile. Counterfactual limits follow the lower target tier, with no overrides.",
                "Historical LightGBM and tercile thresholds are refitted before each counterfactual signal using labels ending strictly before its 20-session embargo cutoff. The final deployment model is never used.",
                "Counterfactual search uses 1% transfers, a five-state beam and a deterministic 1,500-candidate cap. It supplies no global optimum or causal risk guarantee. Its offline budget differs from the live four-second search.",
                "NIFTY 50 is a cost-free non-investable price-index reference. Adjusted holdings can include distributions. The benchmark is not a total-return or executable comparator.",
                "No slippage, spread, taxes, liquidity capacity, market impact, lot sizes or corporate-action cash accounting. Adjusted close execution is a research convention.",
                "Annualization is 252 sessions, INR risk-free rate is zero, and historical CVaR uses a 95% tail confidence. Rolling CAPM needs 60 observations.",
                "95% intervals use 500 paired circular moving-block resamples of 21 sessions. They condition on observed strategy returns and exclude model/universe-selection uncertainty. Short windows have very few effective blocks.",
                "Strategies were not selected or tuned using this report. Multiple comparisons and experimental uncalibrated model probabilities limit performance claims.",
            ]}
