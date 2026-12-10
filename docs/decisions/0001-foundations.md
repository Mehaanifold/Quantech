# Foundations and audit sources

## Context

The workspace began with standalone liquidity and sector-shock engines. The application needs a reproducible foundation before risk forecasts can be evaluated.

## Decision

Use Python 3.12 for the verified environment, FastAPI and Pydantic for typed contracts, and React 18 with strict TypeScript and Vite for the frontend. Generate frontend declarations from the committed OpenAPI snapshot. Use Yahoo Finance through yfinance for the initial availability audit, with explicitly imported CSVs and provenance metadata as the fallback. Use completed sessions only, ending before the configured exclusive end date.

## Consequences

The initial source can fail or expose uneven history. Final universe approval depends on the audit. Observed benchmark sessions provide a preliminary missing-date reference. Official exchange-calendar and corporate-action checks are required before model training. Cache reads stay offline. Market data files remain local and manifest hashes identify the snapshot.
