# Simulation, recorded-event stress and market regimes

Phase 8 adds three distinct research views over the reviewed cached history. The dashboard uses the applied portfolio's INR positions and valuation date. Without an applied portfolio it labels a separate illustrative equal-value eleven-asset portfolio. Market regimes are benchmark diagnostics independent of portfolio holdings.

The protocol is frozen in `config/phase8.yaml`. The full historical input is the existing `artifacts/backtest/prices.json`, with source checks through its snapshot manifest. These tools do not download prices, use future observations for historical estimation, or change allocation recommendations and saved strategy backtests.

## Seeded distribution experiments

`POST /portfolio/simulate` accepts positions, an exact covered valuation date, generator, estimation length, horizon, path count, block length, seed, drift assumption and terminal-return target. Defaults compare both generators using 252 consecutive completed return observations, 20 future sessions, 2,000 paths, five-session blocks, seed 42 and zero-log drift. API limits include 60–756 estimation sessions, 1–252 future sessions, 100–5,000 paths, 1–60 block sessions and at most 250,000 path-sessions per generator. Total capital is bounded as in portfolio entry.

The Gaussian generator estimates Ledoit-Wolf covariance from daily asset log returns and draws independent multivariate Gaussian log increments. This supplies positive modeled prices without clipping impossible simple-return draws. Covariance shrinkage reduces estimation noise but does not create a heavy-tail or changing-volatility model.

The historical moving-block generator draws joint asset rows in contiguous, non-circular blocks. The same indices apply to all assets, retaining cross-asset and within-block dependence. Blocks remain inside the estimation window. Joins are simulated transitions; edge observations receive different sampling frequencies. Dependence beyond the block length and unobserved tail events cannot be recovered.

Zero-log drift uses zero Gaussian log means and subtracts the sample log mean before block resampling. It does not imply zero expected arithmetic portfolio return. Historical-log drift retains the sample log means as an explicitly selected assumption, with no claim of return-forecast approval. Quantities are represented by initial position weights and buy-and-hold simulated asset growth, so holdings drift during each path. No fees, taxes, slippage, lot sizes, liquidity capacity or separate distribution cash flows are modeled.

Results include terminal loss and target frequencies, their Wilson 95% Monte Carlo sampling intervals, mean/median return, return percentiles, terminal signed-loss VaR/CVaR, INR loss measures and path maximum-drawdown quantiles. CVaR integrates exactly the lower empirical tail mass, including fractional order-statistic mass. All tail measures refer to the selected horizon, not daily or annualized losses. Pointwise INR 5th/50th/95th percentile bands are not individual paths or simultaneous confidence bands. Sampling intervals exclude parameter, source-data and model uncertainty.

Seeds reproduce the calculation for fixed data, settings, numerical environment and code. Tests check a known one-asset Gaussian quantile, deterministic paths, exact empirical tail arithmetic, capital scaling, joint bootstrap dependence and a controlled rare-crash distribution. In that controlled sample bootstrap CVaR exceeds Gaussian CVaR. No such ordering is assumed universally.

The frozen equal-value example has 20-session VaR near 6.085% for both methods. Gaussian CVaR is approximately 7.629%, versus 7.380% for moving blocks. These are observed conditional model outputs, not established future-loss probabilities. Exact examples and summary results are stored in `contracts/simulation.json` and `artifacts/phase8/summary.json`.

Missing held-asset returns reject the complete estimation window; no gaps are filled and no holdings are dropped. Unsupported sleeves such as LIQUIDBEES disable simulation for the entire applied portfolio. Earlier covered valuation dates can be used independently of the latest classifier's date restriction.

## Exact historical event replays

`POST /portfolio/replay` accepts positions, valuation date and a named event ID. Current supplied capital is distributed at the event's starting close using the supplied current weight mix, then each holding is repriced through the ending close. This is a hypothetical replay of the mix, not reconstruction of the investor's historical transactions or original share quantities.

| Event | Starting close | Ending close |
|---|---|---|
| Global financial crisis | 12 September 2008 | 9 March 2009 |
| Demonetisation aftermath | 8 November 2016 | 15 November 2016 |
| February 2018 selloff | 29 January 2018 | 6 February 2018 |
| COVID-19 crash | 19 February 2020 | 23 March 2020 |
| 2022 tightening window | 4 April 2022 | 17 June 2022 |
| 2024 election result session | 3 June 2024 | 4 June 2024 |

Windows were fixed before evaluating their P&L. Exact endpoints and every intervening held-asset/benchmark price must exist. Events ending after the portfolio valuation date are unavailable. Unsupported assets and missing prices return an explicit unavailable result with null portfolio P&L, not a partial or silently shortened replay. The 2008 crisis predates the cached history and is intentionally unavailable.

Available responses include the portfolio path, drifted terminal values, per-holding INR attribution, total INR P&L, event return, risk metrics and NIFTY 50 price-index comparison. Attribution reconciles exactly within numerical tolerance. The frozen COVID example returns approximately −32.523% for the equal-value equity/gold mix. The API and summary retain actual outcomes for every named window.

Adjusted holdings can include distributions; NIFTY 50 is a cost-free non-investable price-index reference. Current surviving instruments, revised source histories and historical calendar limitations remain material. Replays do not model execution costs or liquidity and do not apply hypothetical sector shocks. Optional price-plus-volume-drought execution remains future work; the existing sector and liquidity tools remain independently available.

## Three-state market diagnostics

`GET /market/regimes` serves a versioned offline report; optional `as_of` and `window_sessions` select only covered observations through the requested date. The artifact retains the latest 504 source-calendar sessions and the endpoint defaults to 126. Missing or stale artifacts return distinct recovery states; requests before the covered artifact window or for non-covered dates return a coverage error.

The model is a three-state diagonal Gaussian HMM over NIFTY 50 daily log return, log trailing 20-session annualized volatility and log India VIX. Baum-Welch estimates segmented training sequences using scaled forward/backward expectations. Missing market features split training sequences, so their gaps never count as transitions. Initialization uses deterministic volatility-ordered groups, with variance floors and state-support checks.

Every 21 calendar-session positions, fit standardization and model parameters using only the preceding 756 source-calendar positions, requiring at least 252 finite past observations. Refits are anchored to the original frozen calendar origin, so rolling output windows or appending future observations cannot move past fit boundaries. Labels Calm, Normal and Turbulent order the training-only expected log-volatility centers.

Public predictions use the forward filter. Training can use backward expectations inside past data; displayed probabilities never use future smoothing. Each prediction records its model block. Fit diagnostics expose training dates/counts, separate sequence counts, convergence, iterations, likelihood and state centers. Missing current features produce unavailable state probabilities and reset the inference prior.

Insufficient, collapsed or nonconvergent fits use a labeled rule fallback. VIX at least 25 or trailing volatility at least 25% selects Turbulent; otherwise VIX at least 18 or volatility at least 15% selects Normal; other complete observations select Calm. One-hot rule outputs are not HMM confidence. A fixed iteration budget and tolerance are recorded in the protocol. Tests exercise synthetic latent-state recovery, Bayesian filtering arithmetic, gap transition counts, fallback behavior and unchanged earlier probabilities when future prices are appended.

The current artifact has 502 HMM-filtered observations and two unavailable market-feature observations. No fallback fit was needed on this snapshot; failure paths are covered with controlled tests. Relative latent states and their uncalibrated probabilities are not calibrated crash probabilities, directional return forecasts or causal investment signals. They do not automatically rebalance the portfolio.

## Reproduction and integration

Run `python scripts/build_phase8.py`, then the existing contract export/type-generation workflow. The build reads committed frozen prices, validates source fingerprints, fits historical regime blocks and writes UTF-8 examples and evidence. `artifacts/phase8/regimes.json` binds input manifests, prices, protocol, regime code and build script, and records numerical library versions. API routes expose typed Pydantic/OpenAPI responses with generated TypeScript schemas. `GET /research/options` lists covered assets, event registry, default portfolio and resource bounds.

The dashboard supplies simulation controls and percentile bands, replay paths and attribution, and an accessible regime-history cursor with fit diagnostics. Changed portfolio/settings cancel pending requests and hide stale results. Regime-artifact recovery is independent of simulation/replay availability. Applied unsupported holdings remain visible and are never automatically renormalized.

Run the Python engine/API suite, lint/type checks, frontend build and browser suite. Clean-checkout reproduction uses no raw-market cache or extra model library. Phase 8 adds no dependency. The earlier experimental-model, point-in-time-universe and final-evaluation limitations remain unresolved. After this phase, the two major numbered phases are governance/optional extensions (9) and reproduction/deployment/presentation (10).

This change passed 154 local Python tests and 19 browser tests. A clean repository snapshot reproduced the regime report, summary, simulation fixture and replay fixture exactly, then passed 153 Python tests with one raw-cache-dependent check skipped. Desktop and narrow-screen inspection verified the research views without page-level horizontal overflow.
