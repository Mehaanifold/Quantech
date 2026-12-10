# QUANTECH phased build workflow

Build an INR portfolio research app that predicts a 20-trading-day volatility tier, explains the estimate, tests feasible allocation changes and shows how sector crashes and limited trading capacity affect the holdings. The original build specification supplies the detailed M0–M9 requirements. This workflow incorporates the revisions and makes liquidity and sector crashes part of the first complete release.

## Decisions built into the design

- Display **predicted 20-day volatility tier**, the as-of date, the annualized cutoff values and their training period wherever a tier appears. Default to training-period terciles. Compare fixed annualized cutoffs in the model card. A probability of High refers to realized volatility crossing the upper cutoff.
- Select the production model using a rule fixed before final evaluation. Use development walk-forward mean macro-F1, prefer the simpler model on a predeclared practical tie, and reserve a final chronological period for reporting. Generate probabilities for every candidate, including classical forecasts, with a train-only mapping fitted on inner out-of-fold predictions. Report calibration and severe errors. Use the deployed model for classifier, explanation and counterfactual decisions. For a classical winner show forecast inputs, forecast and cutoffs. For logistic regression show score contributions. For LightGBM show additive per-class raw margins before softmax and label any probability calibration separately.
- Define one-way turnover as half the sum of absolute changes in fully invested weights. Define cost in INR as portfolio value × one-way turnover × configured rate per unit of one-way turnover. Use net changes from current drifted holdings. Derive the search depth from turnover budget divided by transfer step with rounding tolerant of decimal inputs. A 30% budget supports thirty 1% transfers. Enforce the net turnover cap independently. Describe a result as the lowest-turnover qualifying change found in the search. An unsuccessful search reports the best state examined and its probability.
- Liquidity measures depend on the investor's position size. Keep them separate from weight-only volatility features. A sector scenario is a conditional valuation at user-specified shocks. Distinguish an oil-and-gas **equity** shock from a **crude-price** shock, whose effects can differ across producers, refiners and consumers.

## Phase 0 — Foundations and contracts (M0)

Set up Python, FastAPI, React/TypeScript, generated OpenAPI types, lint, type checks, test runners, CI, compose and reproducible setup commands. Define a canonical portfolio with instrument IDs, INR position values when available, normalized weights, valuation date and snapshot ID. Define schemas for data gaps, model identity, scenario assumptions and units. Keep decisions and progress in the repository.

**Exit check.** A fresh checkout starts both services and displays API health. Contract tests verify a real response against its fixture. Build the first portfolio input and results page incrementally from Phase 1 onward.

## Phase 1 — Audit and freeze the data (M1)

Audit the proposed NIFTY 50 benchmark, sector proxies, gold, debt/liquid instruments, India VIX and large-cap stocks. Verify eight years of shared ML price history, missing sessions, corporate actions and price-versus-total-return conventions. Keep point-in-time sector maps, including dated look-through weights for pooled holdings where available. Audit exchange-reported INR traded value separately. If estimating it from price × volume, record units and use compatible same-session unadjusted prices and volumes. Flag stale volume, suspensions and unavailable series. Keep non-investable indicators such as VIX out of portfolio weights.

**Exit check.** Publish the universe, substitutions, distinct price and volume coverage, manifest hashes and benchmark convention. Cached reads work offline. No price-index volume is substituted for an investable holding's liquidity.

## Phase 2 — Portfolio accounting and risk metrics (M1)

Implement the trading calendar, simple-return aggregation, drift between rebalances and annualization. Add volatility, drawdown, Sharpe, Sortino, Calmar, historical and parametric VaR/CVaR, Kupiec coverage, beta, alpha, tracking error, information ratio and capture ratios. State the INR risk-free rate assumption. Add portfolio concentration, sector exposure, correlations and component CVaR.

**Exit check.** Metrics and attribution reconcile on hand-calculated portfolios. A minimal page shows real cached holdings, valuation date and metrics. All later modules consume this representation.

## Phase 3 — Liquidity risk and sector crashes (new core scope, expands M7)

**Liquidity.** Connect dated position values and traded-value histories to the analyzer. Initial assumptions are the median of 20 completed sessions, 10% participation and concurrent liquidation. Show estimated days to exit per holding, sellable INR over 1, 5 and 10 sessions, known unsold INR and unknown INR. Provide volume-stress and participation controls. Label the result as a capacity estimate with constant trading conditions within each run. For weights-only portfolios request a capital amount. Route funds with redemption terms to documented settlement/redemption rules when available, otherwise show unknown. Keep transaction fees and price impact distinct from capacity.

**Sector crashes.** Ship configurable individual banking, IT and oil-and-gas equity shocks and a combined scenario. Treat each percentage as a hypothetical input. Direct shocks reprice mapped sector exposure and hold other mapped sectors flat. Support dated fund look-through without double counting. Show assumed shocks, INR and percentage impact, post-shock value and contributions by holding and sector. With incomplete mapping show mapped P&L, unmapped capital and coverage. For a crude-price or spillover scenario, add a separately identified factor model with documented exposures, calibration window and diagnostics.

**Exit check.** An independently calculated mixed stock/fund example reconciles across both attribution views. Lower volume extends estimated exit time. Missing volume stays unknown and confirmed zero volume gives zero capacity. Double the portfolio size and verify sector percentage impact stays fixed while liquidation time can increase. Expose both tools through typed POST endpoints and working results panels.

## Phase 4 — Validation harness, then volatility forecasting (M2)

Build date-grouped expanding walk-forward evaluation before fitting models. Purge overlapping forward labels and apply the specified 20-session embargo. Fit thresholds, preprocessing, probability mappings and tuning inside training data. Generate reproducible capped synthetic portfolios, sample every fifth trading session and store continuous forward realized volatility. Reuse one point-in-time feature function for training, inference and rebalancing.

Compare persistence, HAR-RV, GARCH/EWMA, logistic regression and LightGBM. Report macro-F1, per-class PR-AUC, Brier score, reliability, confusion, two-tier errors and fold dispersion. Compare naive and purged splits, hold out portfolios as well as dates, and run VIX, trailing-volatility and absolute-tier ablations. Report distinct dates and independent-episode limitations.

**Exit check.** Split invariants, truncated-history tests, shuffled-label controls, synthetic leakage demonstration and determinism tests pass. Save model comparisons and a versioned production bundle tied to the data manifest. Publish the final holdout result under the predeclared selection rule.

## Phase 5 — Explanations, allocation and rebalancing (M3, M5)

Connect model-specific explanations and the plain-language summary to the deployed predictor. Implement equal weight, hierarchical risk parity and shrunk minimum variance with caps, sector constraints and explicit infeasibility handling. Keep optimizer recommendations distinct from a search for a lower predicted tier. Implement bounded sparse-transfer beam search, batched scoring, locked holdings, fixed market-state features, backward pruning and turnover-versus-probability output. Display before/after probabilities, estimated INR cost, trailing risk and backward-looking return changes.

**Exit check.** Allocation invariants and model-specific explanation checks pass. Independently rescore every example. Compare heuristic turnover with exhaustive search on a tiny grid. Exercise already-at-target, unreachable, locked and greater-than-20%-turnover cases. Demonstrate an explanation and counterfactual with a baseline model as well as the tree model.

## Phase 6 — Out-of-sample strategy comparison (M4)

At each rebalance, estimate optimizer inputs from available history, timestamp the decision, apply it at the next eligible execution point and charge costs on actual turnover. Compare original holdings, rolling recommendation, equal weight and the NIFTY 50 benchmark over a common period. Document benchmark return and cost conventions. Keep signal-driven extensions on out-of-fold predictions.

**Exit check.** Future-price perturbations leave prior decisions unchanged. Hand calculations verify drift, fills and costs. Publish growth of ₹100, drawdowns, rolling beta/alpha, turnover, total costs and block-bootstrap intervals after a documented warm-up.

## Phase 7 — First complete dashboard and API (M6)

Integrate manual holdings, quantities and CSV import, dashboard, allocation and counterfactual controls, liquidity analyzer, sector crash explorer, backtest and Model Trust. Surface forecast cutoffs, model identity, uncertainty and coverage where users make decisions. Add accessibility, generated types, fixtures, loading and partial-coverage states, caching and timeouts.

**Exit check.** From a clean checkout a reviewer can import a portfolio, interpret its forecast, test a rebalance, identify its slowest exit, run a banking/IT/oil shock, reconcile the INR loss and inspect validation evidence. Measure classify and counterfactual latency against the original one- and five-second targets on documented hardware.

## Phase 8 — Simulation, historical stress and regimes (M7)

Add seeded shrunk-covariance Gaussian simulation and historical block bootstrap, stated return assumptions, loss/target probabilities and tail metrics. Replay named historical windows only where the data covers them. Compare event replays with hypothetical sector shocks and optionally combine a price shock with a volume drought, applying liquidation capacity to the repriced positions. Add a three-state HMM with a rule-based fallback. Use filtered probabilities with point-in-time parameters for signals.

**Exit check.** Simulations reproduce from seeds. Verify generators on controlled data with known tail differences and report observed differences on real data. Historical P&L reconciles to the cached event window. The UI distinguishes replay, direct shock and statistical simulation.

## Phase 9 — Governance and optional extensions (M8)

Surface exposure limits, quality flags, coverage and decision-support disclosures. Decide after the first release whether to add dynamic allocation and the isolated news layer. If included, backtest dynamic rules net of costs with out-of-fold signals. Validate news outputs against a labeled sample and keep the core operational without an API key.

**Exit check.** Injected policy violations and stale inputs appear in the UI. Removing an optional integration leaves all core journeys working.

## Phase 10 — Reproduction, deployment and presentation (M9)

Pin dependencies, run CI and numerical/property tests, measure endpoint performance, ship cached demo artifacts and deploy the API and frontend. Publish the quickstart, model card, validation report, limitations, architecture diagram, screenshots and technical write-up. Generate result tables from the frozen artifacts, including one real portfolio's exit capacity and sector-shock attribution with their assumptions.

**Release gate.** A stranger can reproduce the headline results offline from the identified snapshot, run every core page and trace each displayed number to its inputs. Record measured findings, including baseline wins or failed searches, before drafting résumé bullets.

## Implementation status

Phases 0–6 now have integrated research implementations, including reviewed cached data, risk metrics, liquidity and sector tools, purged model evaluation, explanations, allocation/counterfactual engines and chronological strategy backtests. The API and dashboard expose their current artifacts. See `docs/PROGRESS.md` for evidence and remaining gaps. Phase 6's current data supports only three short independent windows; it does not clear production model-selection, point-in-time universe or untouched final-holdout requirements. Full portfolio imports, liquidity-aware execution, further simulations/regimes and release/deployment validation remain future work.
