"""Rebuild nested chronological calibration research from the frozen price panel.

All historical scores are retrospective, including the previously inspected holdout.
Selection uses purged development folds only. No final-test score is manufactured.
"""

import argparse
import hashlib
import json
from importlib.metadata import version
from pathlib import Path

import numpy as np
import yaml

from quantech.config import ROOT
from quantech.data.frozen import frozen_panel
from quantech.fingerprints import text_sha256
from quantech.ml.calibration import apply_calibration, portable_raw
from quantech.ml.calibration_research import (
    calibration_split, fit_base, fit_calibrator, portable_model, probability_metrics, raw_margins, paired_probability_intervals,
)
from quantech.ml.dataset import build_dataset, generate_portfolios
from quantech.ml.features import FeatureEngine, MODEL_FEATURES
from quantech.ml.thresholds import label_volatility
from quantech.validation.splitters import development_holdout, PurgedWalkForward


def bounds(frame):
    return {"rows": len(frame), "dates": int(frame.date.nunique()), "feature_start": str(frame.date.min().date()),
            "feature_end": str(frame.date.max().date()), "labels_through": str(frame.label_end.max().date())}


def split(data, calendar, settings):
    return calibration_split(data, calendar, settings["inner_calibration_fraction"], settings["embargo_sessions"],
                             settings["minimum_fit_dates"], settings["minimum_calibration_dates"])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "artifacts/calibration")
    args = parser.parse_args()
    settings = yaml.safe_load((ROOT / "config/calibration.yaml").read_text())
    ml = yaml.safe_load((ROOT / "config/ml.yaml").read_text())
    legacy = json.loads((ROOT / "artifacts/classifier/metadata.json").read_text())
    prices, panel_hash = frozen_panel()
    assets = legacy["assets"]
    portfolios = generate_portfolios(assets, ml["portfolios"], ml["seed"])
    engine = FeatureEngine(prices[assets].pct_change(fill_method=None), prices["^NSEI"].pct_change(fill_method=None), prices["^INDIAVIX"])
    # Reconstruct from reviewed prices, not an unverified training Parquet cache.
    data = build_dataset(engine, portfolios, ml["horizon"], ml["stride"])
    development_indices, audit_indices = development_holdout(data, prices.index, ml["holdout_fraction"], ml["embargo"])
    development = data.iloc[development_indices].reset_index(drop=True)
    audit = data.iloc[audit_indices].reset_index(drop=True)
    folds = []
    for fold, (training, testing) in enumerate(PurgedWalkForward(ml["n_splits"], ml["min_train_days"], ml["horizon"], ml["embargo"]).split(development, prices.index)):
        fit, calibration = split(development.iloc[training], prices.index, settings)
        test = development.iloc[testing]
        for name in settings["base_models"]:
            model, thresholds = fit_base(name, fit, settings["seed"])
            cal_raw = raw_margins(model, name, calibration[MODEL_FEATURES])
            test_raw = raw_margins(model, name, test[MODEL_FEATURES])
            cal_truth = label_volatility(calibration.fwd_vol.to_numpy(), thresholds)
            truth = label_volatility(test.fwd_vol.to_numpy(), thresholds)
            for method in settings["calibrators"]:
                parameters = fit_calibrator(cal_raw, cal_truth, calibration.date, method, settings["bias_penalty"])
                metrics = probability_metrics(truth, apply_calibration(test_raw, parameters), test.date)
                folds.append({"fold": fold, "model": name, "method": method, "fit": bounds(fit), "calibration": bounds(calibration),
                              "test": bounds(test), "cutoffs": thresholds.tolist(), "parameters": parameters, "metrics": metrics})
        print("Chronological calibration fold", fold + 1, "complete", flush=True)
    comparison = []
    for name in settings["base_models"]:
        for method in settings["calibrators"]:
            rows = [row for row in folds if row["model"] == name and row["method"] == method]
            comparison.append({"model": name, "method": method,
                               **{key: float(np.mean([row["metrics"][key] for row in rows])) for key in
                                  ("date_weighted_log_loss", "date_weighted_brier", "macro_f1", "classwise_ece")}})
    # Stable tie handling follows the predeclared model/method order. Audit scores never select.
    selected = min(comparison, key=lambda row: row[settings["selection_metric"]])
    name, method = selected["model"], selected["method"]
    fit, calibration = split(development, prices.index, settings)
    model, thresholds = fit_base(name, fit, settings["seed"])
    parameters = fit_calibrator(raw_margins(model, name, calibration[MODEL_FEATURES]),
                                label_volatility(calibration.fwd_vol.to_numpy(), thresholds), calibration.date, method, settings["bias_penalty"])
    audit_raw = raw_margins(model, name, audit[MODEL_FEATURES])
    truth = label_volatility(audit.fwd_vol.to_numpy(), thresholds)
    identity = apply_calibration(audit_raw, {"temperature": 1, "bias": [0, 0, 0]})
    calibrated = apply_calibration(audit_raw, parameters)
    audit_result = {"status": "reused_retrospective_audit_not_untouched", "fit": bounds(fit), "calibration": bounds(calibration),
                    "test": bounds(audit), "cutoffs": thresholds.tolist(),
                    "identity": probability_metrics(truth, identity, audit.date),
                    "calibrated": probability_metrics(truth, calibrated, audit.date),
                    "paired_uncertainty": paired_probability_intervals(truth, identity, calibrated, audit.date, prices.index, settings)}
    # Separate deployment refit, retaining a disjoint calibration tail. Never refit base on calibration labels.
    fit, calibration = split(data, prices.index, settings)
    model, thresholds = fit_base(name, fit, settings["seed"])
    parameters = fit_calibrator(raw_margins(model, name, calibration[MODEL_FEATURES]),
                                label_volatility(calibration.fwd_vol.to_numpy(), thresholds), calibration.date, method, settings["bias_penalty"])
    sources = ["artifacts/backtest/prices.json", "artifacts/backtest/snapshot.json", "config/ml.yaml", "config/calibration.yaml",
               "backend/quantech/ml/calibration.py", "backend/quantech/ml/calibration_research.py", "backend/quantech/ml/features.py", "backend/quantech/ml/dataset.py",
               "backend/quantech/ml/evaluation.py", "backend/quantech/ml/thresholds.py", "backend/quantech/validation/splitters.py",
               "scripts/build_calibration.py"]
    hashes = {source: text_sha256(ROOT / source) for source in sources}
    bundle = {"version": settings["version"], "experimental": True, "production_approved": False,
              "model_name": name, "model": portable_model(model, name), "calibration": parameters,
              "thresholds": thresholds.tolist(), "assets": assets, "features": MODEL_FEATURES,
              "as_of": legacy["as_of"], "fit": bounds(fit), "calibration_data": bounds(calibration),
              "panel_sha256": panel_hash, "input_hashes": hashes}
    # Verify safe portable inference agrees with the fitted estimator.
    probe = engine.compute_latest_features_batch(np.array(list(map(lambda w: [w[a] for a in assets], list(portfolios.values())[:10]))))[MODEL_FEATURES]
    np.testing.assert_allclose(portable_raw(bundle["model"], probe), raw_margins(model, name, probe), rtol=1e-10, atol=1e-10)
    args.output.mkdir(parents=True, exist_ok=True)
    model_text = json.dumps(bundle, indent=2, allow_nan=False) + "\n"
    digest = hashlib.sha256(model_text.replace("\r\n", "\n").encode()).hexdigest()
    protocol = args.output / "protocol.json"
    if protocol.exists() and json.loads(protocol.read_text())["model_sha256"] != digest:
        raise ValueError("The prospective protocol already freezes a different model. Use a new output/version; never overwrite its lock.")
    report = {"version": settings["version"], "status": "retrospective_calibration_research",
              "production_approved": False, "selection": selected, "comparison": comparison, "folds": folds,
              "retrospective_audit": audit_result, "frozen_candidate": {k: v for k, v in bundle.items() if k != "model"},
              "candidate_model_sha256": digest, "input_hashes": hashes,
              "libraries": {package: version(package) for package in ("numpy", "pandas", "scipy", "scikit-learn", "lightgbm")},
              "final_evaluation": {"status": "pending_new_prospective_labels", "untouched": False, "score": None,
                                   "reason": "All existing labeled dates were already evaluated and then used by the legacy final model. They cannot become untouched by resplitting."},
              "limitations": ["All historical scores reuse previously inspected market episodes.", "Selection is from development folds only, by equal-fold mean date-weighted log loss.",
                              "Calibration rows share market episodes; probability reliability under future shifts is not established.",
                              "Class thresholds are fitted only to each base-training partition and remain fixed through its calibration and test.",
                              "The new research candidate is separate from the legacy Tree SHAP/counterfactual prototype and historical strategy study.",
                              "Temperature and bias calibration may change class rankings and macro F1. Better log loss does not guarantee better classification or investing outcomes."]}
    (args.output / "model.json").write_text(model_text, encoding="utf-8")
    (args.output / "report.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps({"selection": selected, "audit_identity": {k: audit_result['identity'][k] for k in ('date_weighted_log_loss', 'date_weighted_brier', 'macro_f1')},
                      "audit_calibrated": {k: audit_result['calibrated'][k] for k in ('date_weighted_log_loss', 'date_weighted_brier', 'macro_f1')}}, indent=2), flush=True)


if __name__ == "__main__":
    main()
