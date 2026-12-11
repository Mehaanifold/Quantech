# QUANTECH

Indian-market portfolio risk research with an offline FastAPI service and React dashboard. Enter INR holdings, quantities and marks, weights/capital, or a CSV portfolio, then inspect risk, liquidity, sector stress, experimental volatility classification, constrained allocation and historical research evidence.

The frozen price snapshot ends **9 December 2026**; turnover ends **8 December 2026**. This is a research demo. The legacy LightGBM classifier is experimental, uncalibrated and **not production approved**. A separate calibrated logistic research candidate is available; its prospective final evaluation remains pending new labels. The numbered implementation workflow is complete through Phase 10; scientific and operational approval gates remain open.

## Quickstart

Use Python 3.12 and Node 22. From the repository root, create and activate an environment:

```sh
python -m venv .venv
```

On Windows PowerShell: `.venv\Scripts\Activate.ps1`. On Linux/macOS: `source .venv/bin/activate`.

```sh
python -m pip install -r requirements.lock
npm --prefix frontend ci
python scripts/verify_release.py
python scripts/dev.py
```

Open [the dashboard](http://127.0.0.1:5173) and [API docs](http://127.0.0.1:8000/docs). The committed bundle serves without raw download caches or API keys. Dependency installation needs internet access. First imports can be slow on Windows. Stop both servers with Ctrl+C.

## Production build

```sh
docker compose up --build --wait --wait-timeout 300
```

Open [the production dashboard](http://127.0.0.1:8080). The frontend is compiled and served by Nginx, which proxies `/api/` to a private, non-root API container. Both containers use read-only roots. See the [deployment runbook](docs/DEPLOYMENT.md) for integrity readiness, smoke checks, rollback and the boundary before public hosting. This repository does not provision a public hosted service.

## What is implemented

- Reviewed prices, exchange calendars, source fingerprints, quality exclusions and explicit missing-data coverage.
- Contiguous-window return/volatility, drawdown, VaR/CVaR, Sharpe/Sortino, benchmark beta/alpha and correlation diagnostics.
- INR turnover exit capacity and configurable banking, IT, oil/gas and other direct sector shocks with holding attribution.
- Purged walk-forward volatility classification, baseline comparisons, native LightGBM serving and local/global Tree SHAP.
- HRP, minimum variance and constrained counterfactual changes, including explicit infeasible results.
- Net out-of-sample strategy tests with next-session execution, turnover costs and independent historical windows.
- Manual values, quantities, weights and strict CSV import with review/apply behavior and shared portfolio state.
- Seeded Gaussian/block-bootstrap simulation, historical event replay and past-fitted filtered market regimes.
- Advisory/enforced governance, exposure limits, coverage/freshness checks and model-trust warnings.
- Locked environments, integrity readiness, offline release verification, production containers and CI/browser checks.

## Evidence and limits

[Generated release results](artifacts/release/RESULTS.md) include full per-strategy CSV values, a real-data illustrative liquidity/sector example, model comparisons and simulation/replay results. Logistic regression leads the purged mean macro F1; persistence leads the later holdout. The saved strategy study contains **227 returns in three independent windows**, with substantial historical gaps. It does not establish an optimizer winner or investable outperformance. Saved backtests use their own recorded portfolio, independent of holdings entered in the page.

[Release validation](docs/RELEASE_VALIDATION.md) records the checks performed. [Reproduction instructions](docs/REPRODUCIBILITY.md) distinguish offline serving, full historical report regeneration and source-dependent ingestion/training refresh. Source age uses the real server clock, so frozen evidence will become stale. Integrity readiness is not a model or investment approval.

## Calibration and prospective research

[Calibration results](artifacts/calibration/RESULTS.md) compare identity, temperature and temperature/class-bias methods under chronological purged validation. Development log loss improved for the selected logistic candidate; improvement did not hold reliably on the reused later audit. The dashboard and API expose this separate candidate without replacing the recorded Tree SHAP/counterfactual model.

The [locked final-test protocol](docs/CALIBRATION_AND_FINAL_EVALUATION.md) requires 126 future feature sessions after 11 December 2026 and their twenty-session forward labels. Every existing labeled period had already been used, so an untouched final score cannot be produced from this snapshot. `python scripts/prospective_validation.py evaluate` reports the current pending status.

## Documentation and presentation

- [Architecture](docs/ARCHITECTURE.md), [technical write-up](docs/TECHNICAL_WRITEUP.md), [reviewer demo](docs/DEMO.md), [project presentation](docs/presentation/README.md).
- [Data quality](docs/DATA_QUALITY_REVIEW.md), [risk metrics](docs/RISK_METRICS.md), [liquidity/scenarios](docs/PORTFOLIO_TOOLS.md), [portfolio import](docs/PORTFOLIO_IMPORT.md).
- [Model card](docs/MODEL_CARD.md), [validation](docs/VALIDATION.md), [classifier API](docs/CLASSIFIER_API.md).
- [Allocation/counterfactuals](docs/ALLOCATION_AND_COUNTERFACTUALS.md), [backtesting](docs/BACKTESTING.md), [simulation/replay/regimes](docs/PHASE8_RESEARCH.md).
- [Governance](docs/GOVERNANCE.md), [limitations](docs/LIMITATIONS.md), [progress and research gates](docs/PROGRESS.md).

## Development checks

```sh
pytest backend/tests -q
ruff check --config backend/pyproject.toml backend scripts
mypy --config-file backend/pyproject.toml
python -m quantech.api.main
npm --prefix frontend run types
npm --prefix frontend run lint
npm --prefix frontend run build
```

Browser tests run from `frontend` with `npx playwright test`; install Chromium first. See the reproduction guide for production-browser checks and the complete clean-checkout procedure. Regenerate release fingerprints with `python scripts/build_release.py` only after reviewing intentional source/evidence changes.
