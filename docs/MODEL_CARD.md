# Initial experimental volatility classifier

## Intended use

Research on relative twenty-trading-session portfolio volatility tiers in an eleven-instrument equity/gold universe. This stage builds the evaluation pipeline and model prototype. Production approval is false. The dashboard labels the classifier as experimental and displays its date, training cutoffs, probabilities and raw-margin SHAP evidence.

## Dataset and targets

The current frozen snapshot produces 118,500 portfolio/date rows across 300 capped synthetic portfolios and 395 distinct dates. Eligible feature dates run from 10 January 2011 through 5 November 2026. The later held-out block starts on 20 January 2023. Quality gaps and the required 252-session lookback remove large portions of the raw history.

Portfolio weights are long-only and sum to one, with a forty-percent single-asset cap. Initial portfolios include equal weight and deterministic IT, banking and gold tilts. Remaining vectors use seeded Dirichlet draws with concentration selected from 0.2, 0.5, 1 and 3, rejecting cap violations.

Continuous forward volatility is the sample deviation of daily portfolio simple returns over t+1 through t+20, multiplied by the square root of 252. Constant daily weights imply daily rebalancing for this target. The stored dataset contains continuous outcomes, and fold-specific terciles define Low, Medium and High during evaluation.

Relative tiers describe position within the training volatility distribution. They do not estimate probability of a financial loss. The inference example includes the actual annualized cutoffs.

## Features

Weighted sixty-session beta and pairwise correlation, HHI, top-three concentration, twenty- and sixty-session portfolio volatility, drawdown relative to a 252-session peak, sixty-session return skew and excess kurtosis, India VIX level and its twenty-session proportional change. VIX features represent market state. The remaining features change with portfolio weights.

All windows end at the feature date. Missing sessions remain missing. Training, feature checks and inference share FeatureEngine.compute_features. The pairwise correlation feature uses weight-product normalization over distinct active assets. A single active holding has pairwise correlation zero by convention.

## Baselines and models

Persistence uses trailing twenty-session volatility. HAR-RV is a daily-data proxy regression using annualized absolute one-day return and five-/twenty-two-session sample volatility. It lacks intraday realized-variance data. EWMA uses span sixty and a constant future-variance assumption for the twenty-session horizon.

Logistic regression fits a training-only standard scaler and balanced class weights. LightGBM uses 300 trees, maximum depth four, fifteen leaves, learning rate 0.05, balanced class weights, seed 42 and two workers.

The experimental final bundle is fixed to LightGBM to start the tree-classifier implementation. A production model has not been selected.

## Initial measured evidence

| Model | Purged mean macro-F1 | Fold standard deviation | Later held-out macro-F1 |
|---|---|---|---|
| Persistence | 0.455727 | 0.063388 | 0.468080 |
| HAR-RV daily proxy | 0.419173 | 0.075103 | 0.370518 |
| EWMA | 0.430450 | 0.061833 | 0.462362 |
| Logistic regression | 0.481894 | 0.055764 | 0.424888 |
| LightGBM | 0.449040 | 0.077654 | 0.434342 |

The table is rounded for reading. Full values and per-fold evidence are generated in artifacts/model_comparison.csv and artifacts/validation_report.json. Logistic regression leads the cross-validation means. Persistence leads the later held-out block.

LightGBM's shuffled-row mean macro-F1 is approximately 0.789554. The purged mean is approximately 0.449040. This comparison demonstrates the sensitivity to evaluation design and training-set composition. It supplies no evidence of a profitable trading strategy.

## Limitations and pending work

Liquid BeES is excluded until its distribution-aware total returns are verified. Historical NSE session discrepancies remain under review. Present-day universe selection creates survivorship bias. Retrospective data corrections carry revision risk. Synthetic portfolios share market episodes, so row counts substantially exceed effective independent observations.

Classifier probabilities are uncalibrated. Classical point forecasts have no class-probability mapping yet. Calibration and probability mappings require inner training-only evaluation. A GARCH alternative to the EWMA baseline remains future work.

Latest-session features are complete through 9 December 2026 following 28 official-source price repairs. The API serves that explicitly dated snapshot with Tree SHAP explanations. The final model uses labels realized through 4 December 2026. Its current prediction and SHAP display are excluded from evaluation score tables. Source revisions and retrospective universe choices remain disclosed.

The development bundle and dataset are local generated files. Deployment uses native LightGBM text, a reviewed 320-session price panel and versioned metadata. Rebuild these from the identified cache. The API loads the committed native model and remains offline.

## Calibration research follow-up

A separate calibrated logistic candidate now uses nested chronological base/calibration splits and development-only log-loss selection. It remains experimental, with weaker reused-audit log loss and no untouched final score. The LightGBM prototype described above retains its original model and Tree SHAP behavior. See [calibration and prospective evaluation](CALIBRATION_AND_FINAL_EVALUATION.md) for complete measured evidence and the frozen future protocol.
