# QUANTECH

Indian-market portfolio research in INR, covering volatility forecasting, explainability, rebalancing, liquidity capacity and sector stress. Development follows [the phased workflow](PROJECT_WORKFLOW.md).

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
