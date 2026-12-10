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

## Next phase

Review flagged rows and distributions, confirm investable proxies and dated sector maps, verify NSE sessions and implement the complete risk-metrics layer with hand-calculated examples. Keep VIX and non-investable indices outside executable portfolio holdings.
