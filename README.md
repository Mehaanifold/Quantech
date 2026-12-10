# QUANTECH

Indian-market portfolio research in INR, covering volatility forecasting, explainability, rebalancing, liquidity capacity and sector stress. Development follows [the phased workflow](PROJECT_WORKFLOW.md).

Enter manual INR values, quantities with dated INR marks, or CSV holdings under **Your portfolio**. Review and apply one portfolio across the current analysis tools. Read [the portfolio entry guide](docs/PORTFOLIO_IMPORT.md) for CSV schemas, API routes, coverage and session-memory behavior.

Phase 8 adds seeded simulations, exact historical event replays and past-filtered market regimes for the applied portfolio. Read [the Phase 8 research guide](docs/PHASE8_RESEARCH.md). Reproduce its offline evidence with `python scripts/build_phase8.py`.

Phase 9 adds shared exposure policies, selective enforcement, source-quality checks and model-trust evidence. Read [the governance guide](docs/GOVERNANCE.md). The model remains experimental; these controls do not imply production approval.

## Run locally

Use Python 3.12 and Node 22. On Windows, run these commands in PowerShell from the repository root.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.lock
npm.cmd --prefix frontend ci
.\.venv\Scripts\python scripts/dev.py
```

Open http://localhost:5173 and http://localhost:8000/docs. The initial page reports API health and data audit status. If Python is installed elsewhere, substitute its executable in the first command. With an activated environment and GNU Make, use `make setup` and `make all`.

## Refresh and inspect data

```powershell
.\.venv\Scripts\python scripts/data_audit.py
```

Read [the data audit](docs/DATA_AUDIT.md), `data/manifest.json` and `artifacts/data_audit.json`. Refresh is explicit. `load_prices(ticker)` reads only local snapshots. Preserve the local parquet files to reproduce an audited snapshot.

Run `python scripts/review_data.py` and `python scripts/build_risk_report.py` with the project environment to generate reviewed quality evidence and descriptive risk tables. Read the [quality decisions](docs/DATA_QUALITY_REVIEW.md) and [metric conventions](docs/RISK_METRICS.md) before interpreting them.

Run `python scripts/fetch_reference.py` before rebuilding reports to refresh the official NSE reference files explicitly. Raw reference responses remain local. The reference manifest, typed report artifacts and fixtures are committed for the offline dashboard. Refreshing inputs invalidates existing report hashes until the review and risk-report scripts are rerun.

The dashboard at http://localhost:5173 displays the saved risk report and validation evidence. API routes are GET /risk/report and GET /data/validation. Run `npx playwright test` from frontend for the browser checks. On Windows the tests use installed Chrome. On Linux install Chromium through Playwright first.

The dashboard also accepts INR holdings for interactive liquidity and sector-crash tools. It exposes verified-date coverage, capacity estimates, hypothetical shocks and holding/sector attribution. Read [the tool assumptions and API guide](docs/PORTFOLIO_TOOLS.md). Build the deployable turnover snapshot with `python scripts/build_tool_artifacts.py` after refreshing its official source files.

## Experimental classifier

Run `make train` in the project environment, or run `python scripts/train.py` followed by `python scripts/check_ml_features.py`. The pipeline uses the reviewed local cache and saves six-fold purged evaluation, a final date holdout, five-model comparisons, ablations and feature checks. Dataset and model binaries remain local. Read the [validation design](docs/VALIDATION.md) and [initial model card](docs/MODEL_CARD.md).

The current experiment has 118,500 rows across 395 distinct dates. Logistic regression leads the purged cross-validation means, and persistence leads the later held-out block. The classifier remains experimental while source review and probability calibration are pending.

For provider failures, place an exported `Date,Close,Adj Close,Volume` CSV at `data/imports/<ticker>.csv` with a sibling JSON recording `source` and `price_convention`. Index imports can omit Adj Close. Keep the original export and record its provenance.

## Verify

```powershell
.\.venv\Scripts\python -m pytest backend/tests
.\.venv\Scripts\python -m ruff check --config backend/pyproject.toml backend scripts
.\.venv\Scripts\python -m mypy --config-file backend/pyproject.toml
npm.cmd --prefix frontend run build
```

Regenerate contracts by running `python -m quantech.api.main` from backend, then `npm run types` from frontend. CI verifies that generated snapshots stay committed.

Docker Compose starts the same two services with `docker compose up --build`. Snapshot metadata is included in the API image. Raw market cache is local.

The product is a decision-support research tool. Forecasting, backtesting and integrated portfolio pages are delivered in later phases. See [progress](docs/PROGRESS.md) for verified status.

The experimental classifier now serves the completed 9 December 2026 snapshot. Use POST /portfolio/classify, GET /model/status and GET /model/shap-global, or the dashboard weight editor and SHAP waterfall. See [classification and repair details](docs/CLASSIFIER_API.md).

The classifier editor also drives HRP/minimum-variance allocation comparisons and bounded counterfactual rebalancing. Use POST /portfolio/recommend and POST /portfolio/counterfactual. The dashboard exposes constraints, locks, turnover, costs and before/after evidence. Read [the allocation and search conventions](docs/ALLOCATION_AND_COUNTERFACTUALS.md). Rebuild examples with `python scripts/build_rebalancing_fixtures.py`.
Strategy backtests are documented in [docs/BACKTESTING.md](docs/BACKTESTING.md). Run `python scripts/build_backtest.py` to reproduce the offline report. `GET /backtest/report` serves independent historical windows, execution audits and uncertainty intervals to the dashboard.
