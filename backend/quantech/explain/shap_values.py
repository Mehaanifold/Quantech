"""Normalize multiclass SHAP and check every class against its raw model score."""

from typing import Any
from functools import lru_cache
from threading import RLock

import numpy as np
import pandas as pd
import shap

FEATURE_LABELS = {
    "beta_60": "Benchmark beta", "correlation_60": "Pairwise correlation",
    "hhi": "Concentration", "top3": "Top-three weight", "vol_20": "Trailing 20-session volatility",
    "vol_60": "Trailing 60-session volatility", "drawdown_252": "Trailing drawdown",
    "skew_60": "Return skew", "kurtosis_60": "Return excess kurtosis",
    "vix": "India VIX", "vix_change_20": "India VIX change",
}
CLASSES = ["Low", "Medium", "High"]


def normalize_shap(values: Any, samples: int, features: int, classes: int = 3) -> np.ndarray:
    """Return (samples, features, classes) from legacy lists or current arrays."""
    if isinstance(values, list):
        result = np.stack(values, axis=2)
    else:
        result = np.asarray(values, dtype=float)
    if result.shape != (samples, features, classes) or not np.isfinite(result).all():
        raise ValueError("Unexpected or nonfinite multiclass SHAP output.")
    return result


_explainer_lock = RLock()


def _tree_explainer(model: Any) -> Any:
    with _explainer_lock:
        return _cached_explainer(model)


@lru_cache(maxsize=2)
def _cached_explainer(model: Any) -> Any:
    return shap.TreeExplainer(model, model_output="raw", feature_perturbation="tree_path_dependent")


def tree_explanations(model: Any, features: pd.DataFrame) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    explainer = _tree_explainer(model)
    values = normalize_shap(explainer.shap_values(features), len(features), features.shape[1])
    bases = np.asarray(explainer.expected_value, dtype=float)
    raw = np.asarray(model.predict(features, raw_score=True)).reshape(len(features), 3)
    if bases.shape != (3,) or not np.allclose(bases + values.sum(axis=1), raw, atol=1e-3, rtol=0):
        raise ValueError("SHAP additivity failed against raw class margins.")
    return values, bases, raw


def local_explanation(values: np.ndarray, bases: np.ndarray, raw: np.ndarray,
                      features: pd.DataFrame, class_index: int) -> dict[str, Any]:
    contributions: list[dict[str, Any]] = [
        {"feature": name, "label": FEATURE_LABELS[name], "value": float(features.iloc[0][name]),
         "contribution": float(values[0, i, class_index])}
        for i, name in enumerate(features.columns)
    ]
    positive = sorted([r for r in contributions if r["contribution"] > 0],
                      key=lambda r: r["contribution"], reverse=True)[:3]
    negative = sorted([r for r in contributions if r["contribution"] < 0],
                      key=lambda r: r["contribution"])[:1]
    strongest = positive + negative
    if not strongest:
        narrative = f"The {CLASSES[class_index]} raw score equals its model baseline."
    else:
        parts = [f"{r['label']} ({r['contribution']:+.3f})" for r in strongest]
        narrative = ", ".join(parts) + f" contribute to the {CLASSES[class_index]} raw score."
    return {
        "class_name": CLASSES[class_index], "base_value": float(bases[class_index]),
        "raw_score": float(raw[0, class_index]),
        "additivity_error": float(abs(bases[class_index] + values[0, :, class_index].sum() - raw[0, class_index])),
        "units": "raw_margin", "contributions": contributions, "narrative": narrative,
    }
