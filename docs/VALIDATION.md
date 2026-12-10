# Purged walk-forward validation

The initial classifier experiment predicts annualized realized volatility over the next twenty trading sessions. A sample is one portfolio on one date. Hundreds of portfolios share the same market dates, and adjacent twenty-session labels overlap. Splitting those rows randomly exposes the model to related outcomes on both sides of the split.

## Session rules

PurgedWalkForward receives the complete reviewed session calendar separately from sampled rows. Its defaults are six expanding folds, a 504-session initial warm-up, a twenty-session label horizon and a twenty-session embargo. All rows on a date stay together. Test dates move forward and training sets grow.

A training observation is eligible only when its label end is strictly before the first test date minus the embargo. In session positions, the default rule is d + 20 < test_start - 20. Explicit longer label ends tighten the restriction. A post-test embargo is unnecessary because all training observations precede the test block.

```text
earlier sessions                                      later sessions
[ expanding training ][ forward-label purge ][ embargo ][ test dates ]
                       label_end < test_start - embargo
```

Warm-up and gaps count sessions from the calendar. Dataset sampling occurs every fifth session. The 504-session warm-up therefore represents approximately two trading years, even though quality gaps can leave many fewer eligible training dates. Each fold report records both rows and dates.

Test blocks have equal counts of eligible dates. Their calendar durations can differ where missing-price windows remove observations. The report saves each test window's start and end.

## Final chronological block

The last twenty percent of eligible dates form the held-out block. Development data exclude labels reaching its twenty-session embargo. Model parameters and the experiment design were fixed before evaluating this block. The saved final experimental LightGBM bundle is subsequently fitted on all fully realized labels. Its predictions are excluded from the cross-validation and held-out score tables.

The results are initial research evidence. Current source limitations and synthetic-portfolio dependence prevent production approval. Further research informed by the held-out results will require a new untouched evaluation period before a final production claim.

## Controls and sensitivity

- Property tests cover date grouping, strict horizon-plus-embargo separation, expanding training and moving test windows.
- A randomized-label control fits logistic regression to independent noise features and random class labels. Its mean macro-F1 is compared with one third using an absolute tolerance of 0.08.
- A simulated persistent-volatility demo gives portfolios a shared date fingerprint. Shuffled row evaluation can memorize that fingerprint. Purged future-date evaluation exposes the failure. This crafted demonstration is labeled synthetic.
- Real LightGBM results are saved under both purged and deliberately shuffled row splits. The shuffled run also trains on larger, temporally mixed sets, so the score difference includes those evaluation differences.
- A sensitivity run holds out sixty entire portfolios as well as future dates.
- Ablations remove VIX, remove trailing-volatility features, or retain actionable features. The no-VIX and actionable-only cases coincide for the current feature set.
- An alternative fixed-label experiment uses annualized volatility cutoffs of ten and eighteen percent.
- Twenty real portfolio/date samples are recomputed after truncating the input history at their feature dates. Relative and absolute comparison tolerances are 1e-10 and 1e-12.

Threshold terciles, scalers, balanced class weights and fitted regressions use each training partition alone. The initial classifiers use fixed parameters. No probability calibrator or tuned hyperparameters are fitted on test data.

## Evidence

Run make train with the project environment active, or execute scripts/train.py followed by scripts/check_ml_features.py. This builds the local dataset and model bundle, raw validation JSON, model comparison CSV/JSON, inference example and feature-check evidence. All market inputs come from the reviewed cache. Training makes no data-provider calls.

The complete report is artifacts/validation_report.json. It includes unrounded metrics, confusion matrices, severe-error shares, class average precision and High reliability bins for models that emit class probabilities. Classical point forecasts leave probability metrics null until a train-only probability mapping is implemented.

The library's ordinary time-series splitter provides useful context for ordered evaluation. This project's separate calendar and forward-label purge address its portfolio/date structure. [Scikit-learn time-series splitting documentation](https://scikit-learn.org/stable/modules/generated/sklearn.model_selection.TimeSeriesSplit.html)
