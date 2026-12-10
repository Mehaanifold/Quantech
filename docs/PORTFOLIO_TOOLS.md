# Interactive liquidity and sector tools

The dashboard's editable INR holdings drive both tools. Its initial amounts are an example portfolio supplied by config/scenarios.yaml. The historical risk report has its own equal-weight sample. Editing tool inputs clears affected results and cancels pending requests.

## API routes

| Route | Purpose |
|---|---|
| GET /portfolio/tools | Supported holdings, scenario groups, presets, mapping date and verified session coverage |
| POST /portfolio/liquidity | Position-size-dependent trading-capacity estimate |
| POST /stress/sectors | Direct hypothetical sector-price shocks and INR attribution |

Request and response fixtures live in contracts. OpenAPI supplies the generated frontend types. Positions must be finite, nonnegative INR values with a positive total. Unsupported tickers and indicator-only holdings return 422. Crash shocks are decimal returns between minus one and zero. Unknown sector names return 422.

## Liquidity

The offline turnover artifact contains twenty completed sessions ending 8 December 2026. It was built by verifying the cached official NSE source-file hashes, then exporting the exchange's INR traded value. It can be served without shipping the full reference files. The runtime checks the snapshot, universe and reference-manifest hashes before calculating. Missing or malformed artifacts return 503. Changed source inputs return 409.

Daily capacity equals median daily INR traded value × participation × available-volume multiplier. Exit sessions equal the ceiling of position value / daily capacity. Each holding exits concurrently. The selected horizon limits sellable INR. Known unsold, unknown capital and estimated sellable capital reconcile to total portfolio value.

Dates without twenty verified observations yield explicit unknown holdings and zero verified coverage. Confirmed zero trading capacity has its own status. Changing position size, participation, available volume or horizon changes the calculation on the next submit. Fees, spreads, nonlinear impact, circuit limits and settlement constraints require further inputs.

## Sector scenarios

Banking, IT, oil-and-gas equity and combined presets are hypothetical inputs. Each mapped rupee receives one direct price shock. Groups whose shocks are zero remain flat. Holdings and sector contributions sum to the mapped gain or loss. If mapping is incomplete, full-portfolio return and post-shock value are null and unmapped capital is shown separately.

The grouping is an explicit analyst assignment dated 8 December 2026. Reliance is a diversified business assigned to the oil-and-gas group as a simplified whole-share scenario proxy. This assignment does not establish its revenue exposure or its response to crude-price changes. Gold and liquid instruments have their own groups. Historical sector membership and statistical spillovers need separate inputs and models.

## Rebuild

With the project environment active and the original official reference files available locally, run the following from the repository root.

```powershell
python scripts/build_tool_artifacts.py
python -m quantech.api.main
npm.cmd --prefix frontend run types
```

For a fresh source refresh, run scripts/fetch_reference.py first. Keep the original market snapshot consistent with its manifest. Runtime endpoints stay offline.

Tests cover API contracts, hand-calculated sector attribution, volume droughts, insufficient coverage, partial mappings, zero capacity, invalid inputs, stale artifacts and nonfinite JSON. Browser tests exercise real results, edited holdings, changed volume, out-of-coverage dates, clearing stale results and narrow screens.
