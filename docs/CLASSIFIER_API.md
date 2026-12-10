# Volatility classification and Tree SHAP

## Current snapshot

The offline classifier supports 9 December 2026. Its training labels are fully realized through 4 December 2026. The model remains an experimental LightGBM prototype. The held-out comparison continues to favor persistence, and class probabilities remain uncalibrated.

POST /portfolio/classify accepts a weights object summing to one, plus an optional as_of date. Omitted supported assets receive zero weight. Unsupported holdings, invalid totals and dates outside this model snapshot return structured 422 errors. Missing deployment artifacts return 503. Input or model-content fingerprint changes return 409.

```json
{"weights":{"TCS.NS":0.3,"HDFCBANK.NS":0.3,"RELIANCE.NS":0.2,"GOLDBEES.NS":0.2},"as_of":"2026-12-09"}
```

Responses include the predicted relative twenty-session volatility tier, all class probabilities, annualized cutoff values, features, model identity and two explanations. One explanation covers the predicted class and the other covers High. GET /model/status exposes the training feature period and the date through which labels were realized. GET /model/shap-global exposes descriptive mean absolute contributions on 500 sampled training rows.

## Explanation units

TreeExplainer uses the tree-path-dependent method and raw model output. For each class, its baseline plus feature contributions must reproduce that class's raw model score within 1e-3. A helper supports both legacy per-class lists and current three-dimensional SHAP arrays.

Multiclass raw scores are logits. Probabilities follow a softmax across all class scores. An individual SHAP contribution changes a raw score. The API labels its units raw_margin, and the UI labels them raw class margin / logit units. The waterfall and contribution table show signs, magnitudes and feature values. The deterministic narrative lists leading positive contributions and the strongest negative contribution. Global importance describes the final model's training sample.

The explanations describe model associations. The fixed LightGBM prototype supports this tree explanation interface while production model selection remains open. [SHAP TreeExplainer documentation](https://shap.readthedocs.io/en/stable/generated/shap.TreeExplainer.html)

## Repair evidence

Four affected dates occurred in the recent window. The repair ledger contains 28 values.

- India VIX on 1 January 2026 uses the official index close of 9.19.
- NIFTY 50, India VIX and eleven equity/gold holdings on the 1 February and 8 November special sessions use official daily files.
- Gold BeES on 9 December uses the official close of 105.57.

Raw snapshots stay unchanged. Missing adjusted equity values use official closes multiplied by the previous provider adjustment factor. The next available provider factor must confirm continuity within relative tolerance 1e-6. The special-session factor, verification dates, source file hashes and calculation method are recorded in data/price_repairs.json. The latest Gold BeES factor is one and its adjusted and close series coincide.

This is retrospective source reconciliation. The earlier held-out evaluation was already inspected, and the rerun reflects a revised data version under the same fixed experimental protocol. A new untouched period is needed for future production claims. Historical gaps outside the repaired recent window and the Liquid BeES distribution convention remain open.

## Rebuild and deployment

```powershell
python scripts/repair_latest_features.py
python scripts/review_data.py
python scripts/build_risk_report.py
python scripts/train.py
python scripts/check_ml_features.py
python scripts/build_classifier_artifacts.py
python -m quantech.api.main
npm.cmd --prefix frontend run types
```

The repair command explicitly fetches any absent official index files and uses the existing verified equity reference files. Training and inference stay offline.

Deployment files in artifacts/classifier contain native model text, the reviewed recent price panel, metadata, a classification fixture and global SHAP evidence. Runtime verifies source, model, panel and SHAP fingerprints before serving. The API caches the parsed model and rolling feature engine by model and panel fingerprints. Requests recompute features for their actual weights.

The native model avoids requiring the local joblib development bundle in deployment. The Docker image installs the OpenMP runtime required by LightGBM. The global quality report keeps raw-source flags and adds a separate completed latest-feature-window check.
