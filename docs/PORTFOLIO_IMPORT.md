# Portfolio entry and shared analysis

The dashboard accepts manual holdings and UTF-8 CSV files. Review creates a stateless normalized portfolio. Apply connects that reviewed portfolio to current risk metrics, classification/SHAP, allocation/counterfactual tools, liquidity and sector stress. Draft edits leave the applied portfolio unchanged until a new review is applied. Applying a changed portfolio cancels pending old calculations and clears old results. Clearing it returns to the separate illustrative portfolios.

The app keeps the applied portfolio in browser memory for the current page session. It has no portfolio database, automatic browser persistence or broker execution. Refreshing the page returns to the examples. CSV contents are sent to the API for validation when Review is requested; neither the raw file nor the normalized portfolio is saved on the server.

## Entry formats

Use a common valuation date for all rows and INR amounts only. The supported-instrument list is provided by `GET /portfolio/entry-options`. Case and surrounding spaces in tickers are normalized. Duplicate tickers are rejected; consolidate lots before importing. Unknown instruments and index identifiers are rejected. Valid supported holdings with missing model coverage remain in the portfolio.

Choose one format per portfolio:

| Format | Required row fields | Portfolio capital |
|---|---|---|
| Position values | ticker, value_inr | Derived by summing values |
| Quantities | ticker, quantity, price_inr | Derived from quantity × unit price |
| Weights | ticker, weight_percent | Required separately in INR |

Quantity marks must be the user's own unadjusted INR prices for the stated valuation date. The API does not fetch prices or substitute adjusted historical prices for current share marks. Valuations are user-supplied and unverified. Fractional quantities are allowed for research; lot sizes and tradability are not checked.

All input amounts and derived position values must be positive. Individual amount fields and total capital are bounded at INR 1,000,000,000,000,000, with a minimum derived position value of 0.00000001. Weight percentages must total 100% within 0.000001 percentage points. Accepted rounded totals are normalized while preserving the exact input capital. Arithmetic uses Decimal until the canonical numeric API response. All tools then use the same derived positions and weights.

Each normalized snapshot includes the valuation date, data-manifest snapshot ID, user-supplied valuation basis, holdings/quantities/prices, positions, weights, total capital, coverage warnings and a deterministic portfolio ID. IDs are insensitive to row order, ticker case/space and equivalent numeric representations. Quantity/price provenance and entry mode are retained. The ID is a reproducibility identifier, not a server-side saved-portfolio key.

## CSV rules and examples

Files are comma-delimited UTF-8, optionally with a BOM and CRLF line endings. Headers are trimmed and case-insensitive, can be reordered, and must match exactly one schema. Extra/duplicate columns and mixed entry modes are rejected. Quoted fields and blank lines are supported. Each numeric cell contains a decimal amount without a currency symbol or thousands separators. Expressions are never evaluated.

```csv
ticker,value_inr
TCS.NS,60000
HDFCBANK.NS,40000
```

```csv
ticker,quantity,price_inr
TCS.NS,10,3000
HDFCBANK.NS,20,1500
```

```csv
ticker,weight_percent
TCS.NS,60
HDFCBANK.NS,40
```

Weight files require a capital amount in the import form/request. The CSV header determines the format; select the matching format in the dashboard to expose the appropriate capital field and template. The dashboard offers downloads for all three templates. The API limits files to 64 KiB and 25 nonempty holdings. Numeric/schema/duplicate errors identify original CSV line numbers, including blank lines. Imports are atomic: invalid rows never produce a partial portfolio.

## API

`POST /portfolio/preview` accepts `{mode, as_of, holdings, portfolio_value_inr?}`. Holdings use the fields listed above. Capital is allowed only for weight mode. `POST /portfolio/import/csv` accepts `{csv_text, as_of, portfolio_value_inr?}` and infers the mode from its header. Both return the same `PortfolioSnapshot` schema. Examples are committed in `contracts/portfolio_entry.json` and entry settings in `contracts/portfolio_entry_options.json`; OpenAPI and TypeScript schemas are generated with the existing contract workflow.

`POST /portfolio/current-risk` accepts `{positions_inr, as_of}` and computes a complete 252-session hypothetical daily-rebalanced trailing path using current weights. It returns typed risk and benchmark metrics and panel provenance. It is not a reconstruction of the investor's historical quantities, purchases, distributions or fees.

Classification, current risk and allocation currently support the eleven equity/gold holdings at the 9 December 2026 snapshot. A portfolio containing LIQUIDBEES, or using another valuation date, keeps all its holdings but disables those whole-portfolio tools. The API independently checks coverage and dates; no unsupported sleeve is silently dropped or renormalized. Liquidity and sector analysis retain the full applied positions. Missing liquidity stays unknown under the existing capacity policy. The chosen valuation date and capital are carried through to the tools.

The saved strategy backtests remain fixed research portfolios over historical windows. Applying a portfolio does not rewrite or rerun that evidence. With no applied portfolio, the legacy descriptive risk report, classifier and tool examples retain their explicit separate labels.

## Validation and remaining phases

Tests cover fractional quantities, Decimal reconciliation, rounded weights/capital, canonical identity, BOM/CRLF/quotes/blank lines, malformed/oversized files, duplicate/unknown tickers, unsupported model sleeves, nonfinite/negative/overflow inputs and cross-endpoint consistency. Browser tests cover review/apply/edit/clear, quantity and CSV flows, stale-result clearing, invalid UTF-8, model coverage and narrow screens. A clean checkout can exercise the complete import-to-analysis flow using committed offline artifacts.

The local check passed 128 Python tests and 15 browser tests. A cache-free checkout passed 127 Python tests with one raw-cache-dependent test skipped. Loopback HTTP measurements on Windows with an Intel i5-12450H recorded five sequential requests per endpoint: classifier first request 0.555 seconds and subsequent requests 0.032–0.033 seconds; counterfactual requests 0.172–0.206 seconds. The latter used an explicitly overridden 18% ceiling and all five searches qualified. These small local samples exclude browser rendering and concurrency/load guarantees. Exact observations and inputs are in `artifacts/portfolio_entry_latency.json`.

This implements the portfolio-entry and shared-dashboard portion of Phase 7. Three major phases follow: Phase 8 (simulation, historical stress and regimes), Phase 9 (governance and optional extensions), and Phase 10 (reproduction, deployment and presentation). Earlier research gates remain open, including production model selection/calibration, debt distributions, point-in-time universe/sector reconstruction and stronger final evaluation. These are tracked gaps, not additional numbered phases.
