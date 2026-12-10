# Reviewed user valuations and one applied portfolio

## Context

Separate illustrative weight and INR editors can describe different portfolios. Quantity valuation requires compatible unadjusted share prices; existing adjusted histories are suitable return inputs but cannot supply those marks. Some supported holdings have no eligible model return series.

## Decision

Normalize manual values, quantity/price pairs and weight/capital inputs through stateless API previews. Validate CSV atomically with row-level diagnostics. Use Decimal accounting, reject duplicate/unknown tickers and return a provenance-bearing portfolio identity. Keep user marks explicit and unverified. Apply one reviewed snapshot across all current-portfolio tools, with preview edits isolated until application.

Disable whole-portfolio risk/classification/allocation when a sleeve or valuation date lacks coverage, retaining every holding for supported tools. Keep saved research backtests independent. Keep portfolios in page-session memory without automatic persistence or order execution.

## Consequences

Investors supply dated quantity marks. Refreshing the page clears the applied portfolio. Unsupported model sleeves remain visible and cannot be hidden through automatic reweighting. Separate legacy examples remain available when no user portfolio is applied. This completes the requested Phase 7 entry integration; three numbered phases remain, alongside documented research/release gates.
