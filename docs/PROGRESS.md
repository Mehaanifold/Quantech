# Build progress

## Phase 0

Implemented the installable backend, typed health and audit endpoints, canonical portfolio schema, JSON fixtures, OpenAPI snapshot and generated frontend types. The React page reaches both endpoints through Vite. Added pinned Python and Node dependency files, CI configuration, pre-commit lint configuration, Dockerfiles, Compose, Make commands and a cross-platform development launcher.

Verified locally on Windows with Python 3.12 and Node 22.

- Fifteen tests pass, covering contracts, input validation, missing returns, cache round trips and existing risk calculations.
- Ruff and strict mypy pass on the configured scope. Frontend lint, TypeScript and production build pass.
- Both development servers start through one command. HTTP checks through the frontend proxy return healthy API and available audit evidence.
- Compose configuration validates. Image builds and container startup await an available Docker engine. Hosted CI has not run.

## Initial Phase 1 data audit

Fetched all 19 candidates with Yahoo Finance through yfinance. Cached actual returned histories locally, with content hashes and conventions in data/manifest.json. The snapshot ends before 10 December 2026. Common usable history spans approximately 15.4 years and 3,760 sessions. See DATA_AUDIT.md for per-instrument coverage and artifacts/data_audit.json for quality flags.

Gold and liquid ETF histories stop at 8 December while most series stop at 9 December. Stale prices and outliers require investigation. Exchange-session validation, corporate-action validation, reliable turnover inputs and fund distribution conventions remain part of completing the data engine. The candidate universe clears the initial availability gate. It remains provisional for model training.

## Data-quality review and risk layer

Reviewed the original snapshot and recorded source-backed decisions in DATA_QUALITY_REVIEW.md. The research loader verifies snapshot hashes, quarantines two split-window Gold BeES prices and excludes Liquid BeES returns pending verified reinvested-distribution data. The quality report retains documented Infosys/SBI events and VIX jumps, and records exact coverage dates and maximal stale runs.

Implemented descriptive risk metrics, strict session alignment, Kupiec coverage and buy-and-hold versus daily-rebalanced aggregation. The reproducible cached-data report includes every complete return window and the longest-window example. See RISK_METRICS.md for formulas, units, null behavior and sample assumptions.

Twenty-eight tests pass, including hand-calculated metrics, tail integration, coverage-test boundaries, accounting drift, missing-return handling, exclusion enforcement and snapshot tampering. Ruff passes. Existing API mypy scope passes. Metrics type checking has not yet been added to that scope.

## Next phase

Resolve the debt/liquid return source, verify NSE sessions and turnover units, then add sector mappings and complete the liquidity/stress adapters. Expose reviewed metrics through API contracts and the dashboard. Keep VIX and non-investable indices outside executable portfolio holdings.

## Risk API, dashboard and validation integration

Added typed risk-report and data-validation endpoints, real-data fixtures and generated frontend contracts. The dashboard displays complete-window risk metrics, holdings, assumptions and validation evidence. Independent request states allow validation to remain usable if the risk report is unavailable.

Added structural validation and the sourced 2026 NSE calendar with amendments. The reference refresh successfully downloaded 39 of 58 requested official files. All twenty recent sessions have official INR turnover for twelve holdings. Four gold split-window files support two explicit research-price corrections. Calendar gaps, including two missing special sessions, remain explicit in report windows.

Thirty-five Python tests pass. Two Chromium browser tests pass for the real-data journey, window selection, mobile width and missing-report recovery. Frontend lint/build, backend lint and the existing API type-check scope pass. The desktop dashboard was visually inspected. Hosted CI and Docker engine execution remain unverified.

Remaining source issues are the Liquid BeES total-return convention, eighteen forbidden older archive downloads, one date-invalid archive response and historical turnover outside the verified recent window. The full return universe remains unapproved for training. The next work should resolve the debt proxy and older session evidence before forecasting, while sector mapping and scenario adapters can proceed independently.

## Interactive liquidity and sector scenarios

Integrated the existing calculation engines through typed GET /portfolio/tools, POST /portfolio/liquidity and POST /stress/sectors routes. Added an explicit dated scenario-group configuration, real-input request/response fixtures and a small deployable official-turnover artifact. Both tools use user-entered INR amounts, and all requests remain offline.

The dashboard supports participation, available-volume stress, horizon and date controls, plus banking, IT, oil/gas and combined presets with editable direct shocks. Results include coverage, exit capacity, unsold/unknown capital, post-shock valuation and attribution. Input changes cancel pending calculations and clear previous results. Reliance's simplified scenario assignment is visible.

Fifty-seven Python tests and four browser tests pass. Backend lint and the configured strict type checks pass, as do frontend lint and build. Desktop tool results were visually inspected. API export and the turnover build reproduce their existing artifacts. Raw caches remain excluded from Git.

The historical-risk display retains its separate portfolio and sample assumptions. The newly integrated tools are independent of forecasting. Next, finish the training-universe evidence and build the date-grouped validation harness before introducing model predictions.

## Purged validation and initial ML classifier

Implemented the explicit-session PurgedWalkForward splitter, strict forward-label purge and embargo, expanding training, date grouping and a separately purged final holdout. Added property tests, randomized-label controls and a clearly synthetic date-fingerprint leakage demo.

Built deterministic capped portfolios, continuous forward-volatility labels, shared causal features, five-model comparisons, unseen-portfolio sensitivity, feature ablations and fixed-cutoff sensitivity. The initial dataset has 118,200 rows and 394 distinct dates. Training and evaluation use the eleven eligible equity/gold holdings, with production approval false.

The initial purged means put logistic regression first at 0.478070 macro-F1. Persistence leads the later holdout at 0.457253. LightGBM scores 0.788432 with shuffled rows and 0.457488 with purged folds. Complete metrics remain in generated artifacts. Current results support continuing the research and retaining the baseline comparison.

Repeated training reproduces the score report. Twenty real-data truncated-history feature checks pass. Local inference demonstrates a historical eligible window and rejects the current incomplete window. Model and dataset binaries stay local. Text fingerprints now normalize line endings so Git checkouts retain source identity across operating systems; raw market-file hashes remain byte-exact.

See VALIDATION.md and MODEL_CARD.md for the initial experimental design and remaining calibration, data-source and model-selection work.

## Latest-session classifier and SHAP integration

Resolved the latest feature gaps with 28 official-source price repairs while retaining the raw snapshots. The repaired feature panel is complete through 9 December 2026. Training now yields 118,500 rows across 395 dates, with labels realized through 4 December.

Added a native deployment model, reviewed price panel, local/global SHAP artifacts, typed classifier endpoints and a dashboard weight editor with probability display and class-selectable waterfall. Every class's additive explanation is checked against raw scores within 1e-3. Inference uses the shared feature function and stays offline.

Eighty local Python tests pass. Browser coverage includes classification, SHAP class selection, mobile width, invalid weights and missing-artifact recovery alongside the existing tools. Raw-margin and softmax language, uncalibrated probabilities, the snapshot date, training period and experimental status are visible.

The revised data rerun retains the original fixed protocol. Logistic regression leads the purged means at 0.481894 macro-F1, while persistence leads the later block at 0.468080. Calibration, production model selection, the debt sleeve and older source gaps remain pending.

## Allocation optimizers and counterfactual rebalancing

Implemented Ledoit-Wolf covariance, HRP recursive bisection and CVXPY constrained minimum variance. Independent post-solve checks cover caps, locked holdings, turnover and estimated-volatility ceilings. Projected variants have explicit labels, and infeasible solves return null weights.

Implemented sparse-transfer beam search, budget-derived depth, batched shared features, backward pruning, target confidence and independent public-classifier rescoring. Results include trades, INR cost, before/after metrics and probabilities, SHAP differences and examined probability/turnover points. The default Low ceiling is infeasible in this universe; a separately labeled eighteen-percent override finds a three-percent model-tier change.

Integrated the tools into the classifier's weight editor with constraint/profile controls, locks, costs and stale-result clearing. Added real-snapshot fixtures and small-grid, numerical and property tests. Serialized cold model/explainer initialization and cached allocation inputs to handle parallel dashboard traffic.

The search remains a bounded heuristic and the classifier remains experimental. Out-of-sample strategy backtesting is the next substantial validation deliverable.

## Out-of-sample strategy comparison

Implemented next-close execution, drifted holdings, actual-turnover fee accounting, execution-cap rejection and separate complete-history windows. Added equal-weight buy-and-hold/periodic references, rolling constrained HRP/minimum variance, historical counterfactual strategies and the NIFTY 50 price-index reference.

Historical counterfactuals refit expanding LightGBM and train-only thresholds at each signal after maturity purging and a 20-session embargo. The deployment model is excluded. Offline searches use a deterministic 1,500-evaluation budget and independently verify selected portfolios. Failed strategies hold existing positions and remain in returns.

Published three independent windows totaling 227 test returns, with net growth/drawdowns, rolling CAPM, turnover, fees, decision audit, coverage and paired block-bootstrap intervals. The typed report endpoint checks provenance; the dashboard supports window/strategy/chart selection and artifact recovery. The frozen historical panel enables offline reproduction without raw-cache downloads.

The evidence is retrospective temporal out-of-sample research, not an untouched final holdout or point-in-time universe reconstruction. Missing data, short windows, static current sectors and survivor selection remain material. The 2022 minimum-variance orders are all rejected at execution turnover limits; the latest default counterfactual strategy makes no trades. Liquidity-aware execution, production model selection/calibration and a stronger final evaluation remain pending.

## Phase 7 portfolio entry and shared dashboard

Added stateless manual INR values, quantity Ã— user-supplied INR mark, and weight/capital entry with Decimal normalization and provenance-bearing canonical portfolio snapshots. Added strict UTF-8 CSV import, three templates, review/apply/edit/clear controls and atomic row-level validation. Inputs reject duplicate/unknown tickers, invalid/nonfinite values, mixed schemas and oversized files.

One applied portfolio now supplies positions, weights, valuation date and capital to current risk, classification/SHAP, allocation/counterfactual, liquidity and sector analysis. Reapplying a changed portfolio clears previous results. Draft edits preserve the applied state. Missing model sleeves and unsupported dates retain all holdings and disable the affected whole-portfolio tools. User valuations remain unverified, saved backtests remain independent and portfolios are held only in page-session memory.

Three major phases remain after this Phase 7 entry deliverable: Phase 8 simulation/stress/regimes, Phase 9 governance/optional extensions and Phase 10 reproduction/deployment/presentation. Earlier research gates remain open as recorded above; no production-readiness claim is implied by the dashboard integration.

## Phase 8 simulation, historical stress and regimes

Added seeded Ledoit-Wolf log-Gaussian and joint moving-block simulations with explicit log-drift assumptions, horizon loss/target frequencies, Monte Carlo sampling intervals, terminal tails, drawdowns and INR percentile bands. Missing held-asset history rejects the full estimation window. Controlled distribution tests verify quantiles, dependence, tail differences and deterministic seeding.

Added exact cached historical event replays with buy-and-hold drift, per-holding attribution and benchmark comparison. Registry coverage includes explicit unavailable 2008 history. The equal-value COVID example returns approximately âˆ’32.523%; actual results and source hashes are retained.

Added a three-state diagonal Gaussian HMM, segmented past-only fitting, calendar-anchored refits and forward-filtered market probabilities, with explicit rule fallback and unavailable-feature states. Future-data tests verify unchanged earlier filtered outputs. The frozen two-year artifact contains 502 HMM-filtered points and two unavailable observations. Numerical versions and input/code fingerprints support reproduction.

Integrated all three views into typed API routes and the shared applied-portfolio dashboard, with controls, charts, coverage, stale-result clearing and independent regime recovery. Two major phases remain: Phase 9 governance/optional extensions and Phase 10 reproduction/deployment/presentation. Optional combined price/volume execution and earlier model/data/final-evaluation gates remain open.

## Phase 9 governance and model trust

Added versioned research policies with asset/sector/HHI limits, live evidence fingerprints, server-date freshness, held-asset coverage, applied-manifest checks and structured model/data warnings. Added per-request advisory/enforce controls and explicit production-model requirements across analytical API routes. Existing exposure breaches remain diagnosable. Enforced optimizers tighten asset/sector caps and independently reject HHI-violating outputs; counterfactual output rejection is explicit.

The dashboard shares controls with analytical requests, clears stale results on changes, displays exposure findings and per-operation eligibility, and surfaces actual baseline comparisons, prototype/calibration status and limited backtest evidence. Current turnover coverage ends one session before the classifier snapshot and is flagged without fabricating capacity. Optional dynamic/news features remain disabled; core calculations require no API key.

Phase 10 reproduction/deployment/presentation is the remaining major numbered phase. This research governance layer does not resolve model selection/calibration, untouched final evaluation, historical universe/source gaps or production execution requirements.

## Phase 10 reproducibility, deployment and presentation

Completed offline bundle integrity verification and deterministic serving comparisons, generated release result tables and per-strategy CSV, and rebuilt backtests/regimes/simulations/replays in a separate checkout without the raw download or backtest dataset cache. Rebuilt numerical results match the frozen reports under the declared tolerance. Source-dependent original ingestion and initial classifier training remain explicitly scoped separately.

Added integrity readiness with tamper/malformed-bundle coverage, digest-pinned non-root production images, a compiled Nginx frontend and internal API proxy, read-only runtime roots, health dependencies and CI production API/browser checks. Added deployment/rollback and reproduction runbooks, current architecture, limitations, technical write-up and reviewer demo. Prepared an editable 12-slide presentation with an actual dashboard screenshot, native tables, citations and speaker notes.

No numbered implementation phases remain. Open research gates are unchanged: calibration/model selection, untouched final evaluation, debt total-return verification, historical universe/calendar reconciliation and liquidity/impact validation. Public hosting and production approval are not implied by completion of the research implementation.

## Research follow-up: calibration and prospective final evaluation

Completed six-fold purged chronological calibration research across logistic regression/LightGBM and three probability maps, with training-only cutoffs, disjoint calibration tails, date-weighted proper scores, reliability bins and paired date-block uncertainty. Development log-loss selection chose logistic regression with temperature/class-bias calibration. The reused later audit shows slightly worse log loss and macro F1; no production promotion is supported. A separate portable candidate is integrated into the API/dashboard, preserving the original Tree SHAP, counterfactual and saved strategy models.

Audited the old holdout: all available labeled periods were previously scored and subsequently included in training, so no existing-history partition is untouched. Locked a prospective model/protocol on 11 December 2026 and implemented same-day prediction capture, pre-outcome Git checks, source/calendar review, complete date/portfolio coverage and one-time final scoring. The required 126 future feature sessions and twenty-session label horizon are not present. Actual untouched final evaluation is **pending unavailable future observations**, with no reported final score. No numbered implementation phases were added; data and operational research gates remain explicit.
