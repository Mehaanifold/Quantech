# Calibration research results

Generated from the frozen report and prospective protocol. All existing historical periods have already been inspected.

## Purged development comparison

Equal-fold means over six chronological outer folds. Each outer training block contains an earlier base fit and a later, disjoint calibration tail. Lower log loss and Brier are better.

| Base model | Calibration | Log loss | Brier | Macro F1 | Classwise ECE |
| --- | --- | ---: | ---: | ---: | ---: |
| Logistic regression | identity | 0.889610 | 0.476833 | 0.478813 | 0.111540 |
| Logistic regression | temperature | 0.786909 | 0.447554 | 0.478813 | 0.075208 |
| Logistic regression | temperature_bias | 0.778623 | 0.442449 | 0.439777 | 0.071900 |
| LightGBM | identity | 1.128401 | 0.595219 | 0.439070 | 0.175297 |
| LightGBM | temperature | 1.003102 | 0.587962 | 0.439070 | 0.161257 |
| LightGBM | temperature_bias | 0.866386 | 0.503229 | 0.364768 | 0.107238 |

Selection by development log loss only: **Logistic regression / temperature_bias**. The reused later audit did not select the method.

## Reused later retrospective audit

The same base model is compared before/after calibration, with its original training-only cutoffs. These are not the old published full-development model's scores and are not an untouched final evaluation.

| Audit version | Log loss | Brier | Macro F1 |
| --- | ---: | ---: | ---: |
| identity | 0.623332 | 0.347954 | 0.426951 |
| calibrated | 0.628548 | 0.347738 | 0.425198 |

Log loss and macro F1 worsened slightly on the reused audit; Brier changed only slightly. This does not demonstrate a reliable improvement or support production promotion.

Paired 95% moving-date-block intervals for calibrated minus same-base identity:

- log_loss: [-0.041806, 0.038703]
- brier: [-0.021270, 0.014903]

Blocks retain all portfolios of each date and do not bridge quality gaps. Both intervals include zero.

## Frozen candidate and prospective test

Base features end 2022-06-23; calibration features end 2026-11-05, with labels through 2026-12-04.

Protocol locked at 2026-12-11T06:10:45.622703+00:00. Test features must be strictly after 2026-12-11. Required sample: the first 126 reviewed sessions, all 300 fixed portfolios, with 20-session forward labels.

**Final status: pending new prospective labels. Final score: unavailable.** No interim outcome scores are released. Existing history cannot be relabeled as untouched. Synthetic portfolios share market episodes and do not multiply the independent sample size.

Frozen candidate SHA-256: `3a5af00cf03045941fcc0f73d2a23513b632ebc6fc0edaa1134921ed0f5fd836`.

The original Tree SHAP/counterfactual prototype and saved strategy evidence retain their recorded models. This candidate is experimental and not production approved.

Full fold boundaries, cutoffs, calibration parameters, class reliability bins and source fingerprints: [report.json](report.json). Future capture/evaluation workflow: [research validation guide](../../docs/CALIBRATION_AND_FINAL_EVALUATION.md).
