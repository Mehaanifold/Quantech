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
