# Phase 9 research governance

The API and dashboard now share versioned research policies, exposure checks, evidence integrity and model-trust findings. These are per-request decision-support controls. They do not certify regulatory compliance, investor suitability or production readiness and never authorize or execute trades.

## Policy and controls

`config/governance.yaml` defines the policy version, profiles, default request mode and a seven-calendar-day source-age limit. Limits are research defaults, not personalized investment recommendations.

| Profile | Maximum asset weight | Maximum mapped sector weight | Maximum HHI |
|---|---|---|---|
| Standard | 40% | 60% | 0.30 |
| Conservative | 25% | 40% | 0.20 |

HHI is the sum of squared normalized holding weights. Sector weights use the existing dated scenario map. Reliance's whole-share oil/gas assignment remains a simplification. Missing mapping is reported as unknown capital weight; it never becomes zero sector exposure or automatic renormalization.

Advisory mode preserves analytical calculations and exposes findings. Existing endpoint validation and provenance checks still apply. Enforce mode blocks affected operations when required evidence, coverage or freshness checks fail. Users can additionally require a production-approved classifier. That explicit requirement blocks classification and classifier-based counterfactuals while approval remains false; model-free calculations remain independently reviewable.

Current portfolio exposure breaches remain diagnosable, including in enforce mode. The system must be able to explain a concentrated portfolio and search for a remediation. Strict optimizer requests tighten their asset/sector caps to the selected policy, even when request overrides are looser. Returned weights receive an independent asset/sector/HHI check. Failed candidates have `governance_rejected` status and null weights/costs. A qualifying classifier counterfactual that fails this independent output check returns HTTP 409 with the proposed weights and rejection reasons. The HHI test is a post-solve check, not a claim that the solver searched the entire HHI-constrained feasible set.

Changing governance controls clears previously displayed current-portfolio calculations and aborts pending requests. Applied holdings are retained. Without an applied portfolio, the review labels its illustrative equal-value portfolio, while each analytical API request independently assesses its actual submitted holdings. Saved historical backtest evidence and market-regime reports remain separately available.

## API contracts and enforcement

`GET /governance/status` returns the active policy and fingerprint, server review date/timezone, source age, evidence records, model comparisons, quality checks and unresolved findings. It always identifies the scope as `research_only`.

`POST /portfolio/governance` accepts `{positions_inr, as_of, selection?, estimation_sessions?}`. Selection fields are `mode`, `profile`, `require_production_model` and optional applied-manifest `snapshot_id`. The response includes normalized weights, sector weights, unmapped fraction, actual/limit checks, structured findings, per-operation eligibility and deterministic portfolio/assessment fingerprints. Review endpoints remain available to explain a failed portfolio.

Analytical POST routes accept these documented headers:

| Header | Meaning |
|---|---|
| X-Quantech-Governance-Mode | advisory or enforce; omission uses configured default |
| X-Quantech-Governance-Profile | standard or conservative; omission uses configured default |
| X-Quantech-Require-Production-Model | explicit classifier approval requirement, effective in enforce mode |
| X-Quantech-Portfolio-Date | applied valuation date for operations without their own as_of field |
| X-Quantech-Portfolio-Snapshot | applied data-manifest SHA-256 identity |

The guard covers current risk, classification, recommendation, counterfactuals, liquidity, direct sector stress, simulation and replay. Existing success response bodies are retained. Response headers provide policy version, policy SHA-256, assessment ID and the operation-specific governance status. Browser CORS exposes these audit headers. HTTP 409 blocking responses include structured governance findings. Missing/invalid policy or an incomplete policy review returns HTTP 503. Malformed controls retain HTTP 422 validation.

These are selectable research settings, not authentication or an irreversible server-side approval workflow. A client can explicitly request advisory analysis. Python engine functions used for offline reproduction are not HTTP enforcement boundaries. No claim is made that this constitutes a broker risk-control system.

## Evidence and quality findings

Each live review reads current source fingerprints. Evidence includes the quality report, classifier metadata/native model/panel/SHAP, purged model evaluation, frozen historical prices, verified turnover, strategy backtests and filtered regimes. Records distinguish verified, missing, invalid and stale evidence. Verified means checked structure and recorded input fingerprints; it is not independent source approval or proof of statistical validity. No raw-market cache is required.

Required evidence failures block only affected operations in enforce mode. For example, historical-price failures affect simulations/replays, while turnover failures affect liquidity. Read-only historical evidence can remain useful when a current forecasting source is stale. Existing engines still perform their own detailed validation; governance preflight eligibility is necessary, not sufficient, for a successful calculation.

Age uses the Asia/Kolkata server date and calendar days, including weekends and holidays. Current classifier/history/turnover source age is distinguished from the supplied portfolio valuation date. Future-dated portfolios and mismatched applied-manifest identities are explicit findings. Exact held-asset estimation windows and twenty-session liquidity coverage are checked without filling gaps or dropping sleeves. Archived replays are not blocked merely because their historical event is old.

The current reviewed turnover artifact ends on 8 December 2026, whereas classifier prices reach 9 December. An applied portfolio dated 9 December therefore has unknown latest-date liquidity coverage. Advisory mode preserves the analyzer's explicit unknown result; enforce mode blocks that liquidity request. It does not fabricate another verified turnover session. Current whole-universe quality flags remain visible, including debt distributions, historical session discrepancies and historical turnover coverage. Eligible equity/gold holdings are checked separately rather than globally blocked by the excluded debt sleeve.

User amounts and quantity marks remain unverified valuations. The system has no transaction-history reconciliation or automated price-mark verification. Sector assignments are current dated proxies and not a historical point-in-time reconstruction.

## Model trust

The trust panel shows model identity, training feature dates, label maturity, relative volatility cutoffs, calibration/approval state, distinct date counts, approximate independent-episode limitations and measured comparisons. Current production approval remains false. LightGBM is the experimental explanation prototype, with uncalibrated probabilities; its presence does not imply it won model selection.

The actual later holdout favors persistence (macro-F1 approximately 0.468) over the LightGBM prototype (approximately 0.434). Logistic regression leads the purged development means. The dashboard presents both evaluations, their fold dispersion and their different purposes. Synthetic portfolio/date dependence, survivor selection and retrospective corrections remain explicit. Three separate strategy windows provide 227 test returns, not an untouched final strategy holdout or proof of profitability. Simulations and relative HMM states are conditional research diagnostics and do not approve allocations.

## Optional extensions and reproduction

Dynamic allocation and news remain disabled and unimplemented. The policy rejects attempts to label these extensions enabled. Core calculations use no external API key, and tests exercise operation with optional API-key variables removed. There is no news sender, scheduled workflow or external publication in this phase.

Run `python scripts/build_governance_fixtures.py` to snapshot illustrative API contracts. These fixtures record their build review date; runtime checks always use the current server date and never serve a frozen trust status. OpenAPI/types use the existing export workflow. Review history is stateless and response-based, with no persistent audit database or user account system.

Tests cover hand-computed asset/sector/HHI exposure, unknown mapping, excluded sleeves, actual fingerprint mismatches, missing/invalid policy/evidence, stale clocks, manifest changes, measured baseline comparisons, explicit production requirements, tightened optimizer caps, independent HHI rejection of both allocation and counterfactual outputs, header validation, stable assessment identities and operation without optional API keys. Browser tests cover visible warnings, policy selection, propagated headers, blocked classifier requests, stale-result clearing, recovery and narrow screens.

Phase 10 reproduction/deployment/presentation is the remaining major numbered phase. Earlier production selection/calibration, stronger final evaluation, source/history and liquidity-aware execution gaps remain release considerations. This governance implementation does not close those scientific or operational gates.
