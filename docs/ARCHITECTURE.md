# Architecture

```mermaid
flowchart TD
    Sources[Reviewed source caches and official references] --> Audit[Calendar and price quality review]
    Audit --> Frozen[Frozen prices, turnover and provenance]
    Frozen --> Engines[Risk, liquidity, sector stress and simulation]
    Frozen --> Training[Purged ML and past-only strategy/regime research]
    Training --> Evidence[Native classifier, saved reports and explanations]
    Input[Manual holdings, quantities or CSV] --> Canonical[Canonical portfolio and applied snapshot]
    Canonical --> Policy[Governance and exposure controls]
    Policy --> API[Typed FastAPI operations]
    Engines --> API
    Evidence --> API
    API --> Proxy[Nginx single-origin API proxy]
    Proxy --> UI[React dashboard]
    Manifest[Release integrity manifest] --> Ready[Readiness check]
    Frozen --> Manifest
    Evidence --> Manifest
```

The scientific modules under `backend/quantech` separate data review, risk metrics, ML features/evaluation, allocation, counterfactual search, backtesting, simulations and regime detection. API models validate inputs/outputs and export OpenAPI contracts; `frontend/src/api.d.ts` is generated from those contracts. The React workspace shares an explicitly applied portfolio across current analyses. Draft edits preserve the applied state; new applications and governance changes invalidate prior results.

Research generation is a build-time process. `scripts/build_backtest.py` reconstructs a training panel from committed historical prices and evaluates past decisions. `scripts/build_phase8.py` refits historical regimes and deterministic examples. Production does not train models or download prices during requests. Native LightGBM text and price panels serve classification/SHAP; committed reports provide historical evidence. No pickle is loaded by the serving classifier.

The release manifest fingerprints serving artifacts, configuration and scientific source code with newline-normalized SHA-256. `/ready` rejects bundle drift. Individual research endpoints retain their own source/model fingerprints. Live governance separately checks real-clock source age, coverage, exposure and model trust. Enforce mode constrains or blocks affected operations; integrity success never changes `production_approved`.

Prices, liquidity turnover, scenario mappings and user valuations have separate dates and assumptions. Missing held-asset inputs remain unknown or block whole-portfolio calculations. Numerical risk uses contiguous eligible windows, ML uses date-grouped purged validation and historical strategies apply later execution with costs. The saved strategy portfolio does not inherit manually entered holdings.

Development uses Vite on 5173 with a proxy to FastAPI on 8000. Deployment uses a compiled frontend and Nginx on loopback port 8080, with an internal API service and no database. Root filesystems are read-only; temporary native-library caches use `/tmp`. See [DEPLOYMENT.md](DEPLOYMENT.md) for operations and [REPRODUCIBILITY.md](REPRODUCIBILITY.md) for the limits of reproduction.

## Independent calibration research

A separate portable logistic candidate and chronological calibration report live under `artifacts/calibration`. The API validates their source fingerprints and frozen prospective protocol before serving `/model/calibration` and `/portfolio/classify-calibrated`. The dashboard distinguishes that candidate from the original Tree SHAP/counterfactual model. The prospective capture/scoring commands operate on later reviewed panels and pre-outcome Git records; no existing-history split is relabeled as an untouched final test. See [CALIBRATION_AND_FINAL_EVALUATION.md](CALIBRATION_AND_FINAL_EVALUATION.md).
