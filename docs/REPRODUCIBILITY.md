# Reproducing the release

## What can be reproduced offline

After installing the locked dependencies, a clean checkout can serve the frozen data, calculate current risk and liquidity, apply sector scenarios, classify portfolios with Tree SHAP, solve allocations/counterfactuals, run seeded simulations and historical replays, and inspect saved out-of-sample strategy/regime evidence. No raw download cache is needed for these paths.

```sh
python scripts/verify_release.py --output artifacts/release/local_verification.json
python scripts/build_release.py
git diff --exit-code artifacts/release/manifest.json artifacts/release/results.json artifacts/release/strategy_results.csv artifacts/release/RESULTS.md
```

Run verification **before** regeneration. Verification fails on a missing or altered manifest entry and compares deterministic API examples with the saved fixtures. The manifest is an integrity check anchored by the reviewed git commit, not a signed attestation. Text hashing normalizes LF/CRLF so Windows and Linux checkouts agree. The manifest excludes itself, generated release tables and machine-specific timing evidence to avoid recursive hashes.

`verify_release.py` checks health, readiness, validation, risk, classifier metadata/SHAP, allocation options, saved backtests, regime evidence and governance status. It recalculates liquidity, sector shocks, simulation, replay, allocation, counterfactual and classifier examples. Numerical comparisons use relative tolerance 1e-6 and absolute tolerance 1e-8 with exact field names, strings and ordering. Timing output identifies the machine, dependency versions and transport. First/warm calls are observations on that run, not throughput or percentile benchmarks.

## Regenerate the historical research evidence

Use a disposable clean checkout, because these commands replace committed outputs:

```sh
python scripts/build_backtest.py
python scripts/build_phase8.py
python scripts/compare_reproduction.py
```

The backtest command reconstructs its synthetic training panel from the committed full historical price panel when its local Parquet cache is absent, then refits models at past decision dates. The regime command refits past-only HMM blocks and rebuilds simulations and replays. These are CPU-intensive research rebuilds, not server startup tasks. The comparison command checks rebuilt reports against git HEAD, reporting numerical-library versions and per-decision native LightGBM serialization digests separately. Refit digests can differ across Windows and Linux; the comparator validates their format and record identities, and still compares source hashes, weights, probabilities, decisions, costs and all numerical outcomes. The deployed model integrity check continues to require its exact saved fingerprint. It uses relative tolerance 1e-6 and absolute tolerance 1e-8; a failure requires review, never an automatic widening of tolerance. Contract generation and release-table generation are separate steps.

## What still needs the original source material

Original market ingestion, distribution-aware total-return verification and the initial classifier training run are not fully reconstructed by the offline serving smoke check. The original audit/refresh pipelines use ignored download caches, source manifests and reviewed corrections. The repository also contains historical reference and training files from earlier work; they are not required in the serving image and do not substitute for a licensed, refreshed source archive. Follow [DATA_QUALITY_REVIEW.md](DATA_QUALITY_REVIEW.md) and [MODEL_CARD.md](MODEL_CARD.md) before revising the snapshot. Do not run refresh flags as part of routine reproduction.

## Checks

```sh
pytest backend/tests -q
ruff check --config backend/pyproject.toml backend scripts
mypy --config-file backend/pyproject.toml
python -m quantech.api.main
npm --prefix frontend ci
npm --prefix frontend run types
npm --prefix frontend run lint
npm --prefix frontend run build
git diff --exit-code contracts frontend/src/api.d.ts
```

From `frontend`, run `npx playwright install chromium` then `npx playwright test`. Ensure the activated Python environment is on PATH. Browser tests start development servers unless `QUANTECH_BASE_URL` points to a running production deployment. CI runs both paths. Raw-cache-only tests may explicitly skip in a clean checkout; frozen bundle verification must not skip.

Live governance warnings depend on the actual server date, independently of deterministic numerical evidence. An old frozen research snapshot must become stale. Future browser checks that assume fresh enforce-mode sources will need a new reviewed snapshot or explicit controlled-clock test coverage; never suppress the runtime freshness checks to keep a demo green.

## Calibrated research candidate

The independent candidate can be rebuilt with `python scripts/build_calibration.py --output .release-check/calibration` and compared using `python scripts/compare_calibration.py .release-check/calibration`. Preserve its frozen protocol and model files. The prospective evaluation command returns pending on the committed history; this is not a skipped or fabricated final score. See [the calibration guide](CALIBRATION_AND_FINAL_EVALUATION.md).

The calibrated candidate example contract is serialized to twelve decimal places to avoid insignificant platform-dependent BLAS digits changing a fixture checksum. Runtime probabilities, portable model coefficients and scientific report values retain full precision. Numerical reproduction comparisons keep their declared tolerance.
