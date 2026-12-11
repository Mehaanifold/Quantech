# Classifier calibration and final evaluation

## What was completed

The new research pipeline compares logistic regression and LightGBM under identity, scalar temperature and shared-temperature/class-bias calibration. It reconstructs the 118,500-row dataset from committed reviewed prices, uses six existing purged development folds, and splits each outer training block into an earlier base fit and a later calibration tail. All portfolios from a date stay together. Base labels must mature strictly before calibration starts minus 20 exchange sessions; calibration labels also mature before the outer test embargo. Class cutoffs are fitted to base-training outcomes only and stay fixed through that fold's calibration and test. Scalers and classifiers never see calibration or test rows during base fitting.

Temperature scaling divides all logits by a positive scalar. The additional class-bias candidate uses `softmax(logits / T + b)` with sum-zero biases, not a feature-dependent model. Temperature is bounded to [0.05, 20], free bias coordinates to [-8, 8], with a 0.001 squared-bias penalty. Calibration minimizes date-weighted log loss without class balancing. Each market date has equal total weight regardless of portfolio count. The fixed candidate grid and primary metric are in [calibration.yaml](../config/calibration.yaml). Temperature scaling follows the held-out post-processing principle described by [Guo et al. (2017)](https://proceedings.mlr.press/v70/guo17a); the shared-temperature/bias variant and these bounds are this project's explicit research choices.

Candidate selection uses equal-fold mean development log loss only. Brier, macro F1, classwise ECE and ten-bin per-class reliability evidence are retained. ECE is a descriptive binned diagnostic, not a guarantee of future reliability. Temperature alone preserves class ranking; class-bias adjustment can change rankings and macro F1. Scores are for relative volatility tiers, not probabilities of losing money.

The selected research candidate is **logistic regression with temperature and class bias**. Development mean log loss changes from 0.889610 for its identity comparator to 0.778623. Macro F1 changes from 0.478813 to 0.439777. On the reused later audit, log loss changes from 0.623332 to 0.628548, Brier from 0.347954 to 0.347738 and macro F1 from 0.426951 to 0.425198. The paired date-block intervals span zero. This is not convincing evidence of improved performance across market states, and the candidate is not promoted to production.

The reused audit model is fitted/calibrated before its audit boundary. A separate frozen candidate is then refitted on all currently available labeled dates with its own disjoint calibration tail; the base model is never refitted on that calibration tail. Its base feature dates end 23 June 2022, calibration feature dates end 5 November 2026, and calibration labels mature through 4 December 2026. The current inference example uses the reviewed 9 December price snapshot. Logistic inference uses saved numeric coefficients and scaling arrays, without loading a pickle. The old LightGBM Tree SHAP and counterfactual prototype, its original comparison table, and the strategy backtests retain their own recorded models and cutoffs. Do not compare scores across those different fits as though only calibration changed.

See [generated results](../artifacts/calibration/RESULTS.md), [full research report](../artifacts/calibration/report.json), [portable model](../artifacts/calibration/model.json) and [locked protocol](../artifacts/calibration/protocol.json).

## Why the final evaluation is pending

The previous training script evaluated every available labeled period, published the later-holdout scores, and then trained the final experimental model on all realized labels. Repartitioning those dates now cannot create an untouched final set. The new historical calibration comparison and later audit are explicitly retrospective. No existing-period score is called final or untouched.

The active prospective protocol (v2) was locked on **11 December 2026**, after the latest reviewed price date. Its stricter same-day commit rule supersedes the archived v1 lock before any prospective captures existed; the model and future-only sample rule are unchanged. It binds the model, source/code fingerprints, all 300 seeded portfolios, thresholds, metric definitions and sample length. The final test is the first **126 reviewed exchange feature sessions strictly after the lock day**, followed by enough observations for every twenty-session forward label. This needs at least 146 new reviewed sessions after the lock day. Exact completion dates depend on the verified exchange calendar and source availability. There are currently zero eligible observed sessions in the committed panel and no final score.

All 300 portfolios must be present on every required date; dates and portfolios cannot be dropped after seeing outcomes. Rows share market episodes. A 126-session sample supplies only roughly 6.3 nonoverlapping twenty-session horizons, so even the future test will have limited independent evidence. Final comparison includes the frozen candidate, its same-base identity probabilities and persistence tiers. Paired uncertainty uses 500 moving-block replicates with twenty feature dates per block. No interim score is released before the entire sample matures. Final completion does not automatically approve the model.

## Rebuild and verify today

```sh
python scripts/build_calibration.py --output .release-check/calibration
python scripts/compare_calibration.py .release-check/calibration
python scripts/summarize_calibration.py --check
python scripts/prospective_validation.py evaluate
```

The final command must report `pending_new_prospective_labels` and `score: null` on the committed history. The rebuild compares the full portable model coefficients, preprocessing, calibration parameters, source fingerprints, partitions and numerical report within relative 1e-6 / absolute 1e-8 tolerance. Library versions and serialized model byte digests are reported separately. Do not rebuild into the frozen candidate directory: the existing protocol prevents silently replacing its model. CI independently rebuilds the calibration research on Linux.

## Future daily capture and one-time final scoring

Continue this protocol only with reviewed, retained source snapshots and verified official exchange sessions. Future panels use the committed historical panel JSON schema and must append to its exact historical prefix, preserving all columns and old values. Changed historical source data or model/code changes require a new protocol/version and prospective window, rather than editing this lock.

Create a source-review manifest using [the pending-review example](../config/future_source_review.example.json). After actual source review, set `status` to `approved_for_research`, `calendar_status` to `official_sessions_verified`, record the reviewer/time/source identity, the panel's normalized-text SHA-256 and the exact appended session list. These fields are review attestations, not cryptographic proof of source authenticity. Retain the underlying source panel, review manifest and retrieval evidence outside the public repository if redistribution rights require that.

On each required feature session, after 17:00 Asia/Kolkata:

```sh
python scripts/prospective_validation.py capture --panel data/imports/reviewed_future_prices.json --review data/imports/source_review.json
```

Capture requires that day's reviewed close and refuses backdating, lock-day predictions and overwriting existing records. It writes all fixed-portfolio predictions and the persistence baseline to `artifacts/calibration/predictions/YYYY-MM-DD.json`. Commit that file on the same feature day in Asia/Kolkata. The evaluator reads committed bytes, rejects working-tree changes, checks both capture and commit are on that feature day and before label maturity, and recomputes the frozen inference from retained prices. Git clocks and review attestations must be trustworthy; the tool cannot prove nobody inspected outcomes privately. Missing early captures cannot be filled retrospectively to rescue this test.

Once all 126 feature dates and their labels mature:

```sh
python scripts/prospective_validation.py evaluate --panel data/imports/reviewed_future_prices.json --review data/imports/source_review.json --output artifacts/calibration/final_result.json
```

Do not specify `final_result.json` while pending; the command refuses to overwrite an existing result file. Preserve and review the result, source identities and capture ledger before committing. The dashboard can then show the completed, protocol-bound final status. No scheduled ingestion, daily capture or future commits have been started by this change.

## API and dashboard

`GET /model/calibration` returns the selected candidate, development comparison, reused-audit metrics and prospective status. `POST /portfolio/classify-calibrated` accepts the existing normalized weights/date schema and returns raw versus calibrated candidate probabilities, its own annualized cutoffs and a scope statement. Both are separate from the legacy prototype. Candidate evidence and the frozen protocol fail closed if bound sources change. Enforced governance with a required production model still rejects the candidate. The dashboard uses the current weights/applied portfolio, clears old candidate results when weights or governance change, and retries research evidence independently.

Distribution-aware debt returns, historical universe/calendar reconciliation, liquidity impact validation and any production authorization remain separate research/operational gates. This work does not claim to resolve them without new verified evidence.
