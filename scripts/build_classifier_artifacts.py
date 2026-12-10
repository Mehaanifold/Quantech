"""Export native model text, reviewed prices and SHAP evidence for offline serving."""

import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from quantech.data.research import load_research_panel
from quantech.explain.shap_values import CLASSES, FEATURE_LABELS, tree_explanations
from quantech.fingerprints import text_sha256
from quantech.ml.features import FeatureEngine

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    bundle = joblib.load(ROOT / "artifacts/models/volatility.joblib")
    for source, digest in bundle["input_hashes"].items():
        if text_sha256(ROOT / source) != digest:
            raise ValueError("Retrain before exporting stale classifier inputs.")
    folder = ROOT / "artifacts/classifier"
    folder.mkdir(exist_ok=True)
    model_path = folder / "model.txt"
    bundle["model"].booster_.save_model(str(model_path))
    prices = load_research_panel(bundle["assets"] + ["^NSEI", "^INDIAVIX"])
    # 320 sessions cover all model lookbacks and preserve actual missing rows.
    recent = prices.tail(320)
    panel = {"sessions": recent.index.strftime("%Y-%m-%d").tolist(),
             "columns": list(recent.columns),
             "values": recent.astype(object).where(recent.notna(), None).values.tolist()}
    panel_path = folder / "prices.json"
    panel_path.write_text(json.dumps(panel, indent=2, allow_nan=False))
    data = pd.read_parquet(ROOT / "data/ml/portfolio_dataset.parquet")
    evaluation = json.loads((ROOT / "artifacts/validation_report.json").read_text())
    sample = data[bundle["features"]].sample(n=min(500, len(data)), random_state=42)
    values, _, _ = tree_explanations(bundle["model"].booster_, sample)
    global_shap = {
        "units": "mean_absolute_raw_margin", "sample_rows": len(sample),
        "purpose": "Descriptive training-sample Tree SHAP importance",
        "classes": {
            name: [{"feature": f, "label": FEATURE_LABELS[f], "mean_absolute_shap": float(v)}
                   for f, v in zip(bundle["features"], np.abs(values[:, :, i]).mean(axis=0), strict=True)]
            for i, name in enumerate(CLASSES)
        },
    }
    (folder / "shap_global.json").write_text(json.dumps(global_shap, indent=2, allow_nan=False))
    engine = FeatureEngine(recent[bundle["assets"]].pct_change(fill_method=None),
                           recent["^NSEI"].pct_change(fill_method=None), recent["^INDIAVIX"])
    weights = dict.fromkeys(bundle["assets"], 1 / len(bundle["assets"]))
    available = engine.compute_features(weights)[bundle["features"]].dropna().index
    as_of = recent.index[-1]
    if as_of not in available or as_of < pd.Timestamp(bundle["available_after"]):
        raise ValueError("Latest-session features or model label maturity remain incomplete.")
    metadata = {
        "version": "volatility-tree-v1", "model_name": "Experimental LightGBM",
        "experimental": True, "production_approved": False,
        "as_of": str(as_of.date()), "label_data_through": bundle["available_after"],
        "training_feature_end": bundle["trained_through"],
        "training_feature_start": str(data["date"].min().date()),
        "assets": bundle["assets"], "features": bundle["features"], "classes": CLASSES,
        "annualized_volatility_cutoffs": bundle["thresholds"].tolist(),
        "input_hashes": bundle["input_hashes"],
        "model_sha256": text_sha256(model_path), "panel_sha256": text_sha256(panel_path),
        "global_shap_sha256": text_sha256(folder / "shap_global.json"),
        "probability_calibration": "uncalibrated", "example_weights": weights,
        "feature_labels": FEATURE_LABELS,
        "limitations": [
            "Experimental equity/gold model with synthetic portfolios and retrospective source corrections.",
            "LightGBM supports this Tree SHAP prototype; production model selection remains open.",
            "Uncalibrated tier probabilities concern relative forward volatility.",
            "Multiclass SHAP explains raw class margins. Probabilities use softmax across all class scores.",
            "The explanatory contributions are model associations.",
            f"Later-date holdout macro-F1 was {evaluation['holdout']['Persistence']['macro_f1']:.3f} for persistence and {evaluation['holdout']['LightGBM']['macro_f1']:.3f} for LightGBM.",
        ],
    }
    (folder / "metadata.json").write_text(json.dumps(metadata, indent=2, allow_nan=False))
    from quantech.api.classifier import ClassifyRequest, classify
    example = classify(ClassifyRequest(weights=weights))
    (folder / "example.json").write_text(example.model_dump_json(indent=2))
    print("Classifier artifact ready", metadata["as_of"])


if __name__ == "__main__":
    main()
