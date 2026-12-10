# Chronological strategy comparison

The frozen protocol in `config/backtest.yaml` compares original equal-weight buy-and-hold holdings, periodic equal weight, constrained HRP, constrained minimum variance, counterfactual rebalancing and the NIFTY 50 price index. The report is available at `GET /backtest/report` and in the dashboard. Changing the current portfolio editor does not rerun these historical portfolios.

## Evidence and limits

The reviewed snapshot through 9 December 2026 supports three independent evaluation windows after the 252-session continuous feature warm-up and minimum prior training span:

| First test return | Last test return | Test sessions |
|---|---|---|
| 24 August 2017 | 29 December 2017 | 88 |
| 11 July 2022 | 23 December 2022 | 114 |
| 4 November 2026 | 9 December 2026 | 25 |

Each starts from equal weights and INR 1,000,000 at the preceding valuation close. Missing common asset/benchmark returns restart warm-up. Coverage includes every complete block and its exclusion reason. The 2011 block lacks enough matured historical training data. All strategies and the benchmark use identical test dates within a window. Windows are never joined into a continuous NAV or pooled into a headline CAGR.

These are retrospective temporal out-of-sample results, using a protocol specified after earlier classifier development. They are not an untouched final holdout. Current surviving instruments, revised adjusted-price histories and static December 2026 sector assignments are used retrospectively. The report is not a point-in-time universe reconstruction. Its short windows and data limitations prevent robust production-performance claims.

The first run shows genuine unsuccessful outcomes. Next-close drift causes minimum-variance orders to exceed the execution turnover cap, including all six scheduled orders in the 2022 window. The latest window produces no qualifying counterfactual trades under default target-tier constraints. These events hold existing positions and remain in reported performance. No fallback strategy or constraint relaxation replaces them.

## Signal and execution accounting

At each scheduled close, every 21 sessions, an optimizer sees only the latest 252 completed return observations. HRP/minimum variance use the existing Medium profile and Ledoit-Wolf covariance. HRP's constrained projection is labeled in the event status. The equal-weight baseline targets equal weights without risk-profile caps. All trading strategies share a 30% one-way turnover budget.

Signals execute at the following eligible session's close. Existing holdings earn that entire session's return first. Holdings drift as each asset accrues its simple return. At execution, one-way turnover is half the absolute weight changes from those drifted holdings. If it exceeds 30%, the complete order is rejected. This deliberately avoids silently changing a constrained signal at execution.

Fees equal pre-fee NAV × actual turnover × 15 / 10,000. Fees reduce NAV proportionally before allocating the remaining capital to target weights. The initial establishment and final liquidation are excluded for all portfolios. A held or rejected order charges no fees. The saved daily path and event log reconcile NAV, turnover and nominal INR fees.

Adjusted-close execution is an idealized research convention. This phase has no spread, slippage, taxes, market impact, volume-capacity, lot-size or corporate-action cash execution model. The separate liquidity analyzer does not constrain these fills. NIFTY 50 is a zero-cost non-investable price index, while adjusted holdings can include distributions.

## Historical counterfactual models

The final deployment model never participates in a historical decision. Each counterfactual signal fits an expanding LightGBM on the shared 300 synthetic portfolios and five-session sampling configuration. Select only rows whose label maturity is strictly earlier than the signal's 20-session embargo cutoff. The training date span must cover at least 504 calendar session positions. Fit tercile cutoffs on that selected training set, then fit the fixed experimental model recipe. No future test row or future label enters thresholds or training.

Candidate features use a truncated signal-date history. India VIX stays fixed during each search. Target one predicted tier lower, with the existing target-tier policy ceilings and no custom overrides. A successful state must satisfy all policy constraints, have argmax at or below the target, and cumulative target-or-lower probability of at least 0.55. Independently rescore selected weights outside the candidate cache.

The offline search keeps the existing five-state beam and 1% transfers but uses a deterministic 1,500-prediction budget, including pruning, instead of the live four-second timeout. This makes offline outcomes reproducible without depending on machine speed. Failed or infeasible searches hold current positions. The model remains experimental and probabilities remain uncalibrated. Lower predicted tiers provide no causal risk guarantee.

Every ML event records feature-training dates, row/date counts, latest label maturity, embargo cutoff, fold-specific volatility cutoffs, model digest, probabilities and search outcomes. Report provenance hashes bind frozen prices, manifests, configuration and calculation code. Library versions are recorded. Historical model fingerprints identify the fitted models without committing thirteen extra model binaries.

## Metrics and uncertainty

Report actual window return, annualized return/volatility, Sharpe, drawdown, tail metrics, benchmark comparison, cumulative and annualized turnover, and total nominal INR fees. Daily paths contain net NAV, drawdown, weights, costs and 60-session beta/annualized alpha. Rolling diagnostics remain unavailable until 60 test returns exist. Annualization uses 252 sessions, the INR risk-free rate is zero, and historical CVaR uses 95% confidence. Annualized short-window returns are extrapolations, not forecasts.

For each window, jointly resample all strategy daily net returns using 500 seeded circular moving-block bootstrap samples of 21 sessions. Report 95% percentile intervals for annualized return, volatility and annualized-return difference from original holdings. Paired resampling preserves contemporaneous comparisons. These intervals condition on the observed paths, do not refit models or account for universe/model selection, and have very few effective blocks. They do not establish a winning strategy.

## Reproduction

Run `python scripts/build_backtest.py` from the configured project environment. The tracked `artifacts/backtest/prices.json` and snapshot provenance support an offline rebuild from a clean checkout. The script regenerates the portfolio training dataset when its price/config/feature fingerprints change; that parquet is an ignored local cache. The report includes all figures displayed in the dashboard.

Use `python scripts/build_backtest.py --refresh-inputs` only to refresh the frozen panel from reviewed local raw caches. This does not download data. New inputs or calculation code require rebuilding the report; the API returns HTTP 409 for stale fingerprints and HTTP 503 for missing/invalid artifacts.

Run `python -m pytest backend/tests`, the Python lint/type checks, frontend type/lint/build checks, and `npx playwright test` from `frontend`. Tests cover hand-calculated next-close fills/fees/drift, execution-cap rejection, missing-window segmentation, training maturity, historical-model and optimizer future-data invariance, bootstrap determinism, rolling CAPM, real artifact reconciliation, API failure states, browser selection/audit/charts, narrow screens and retry.
