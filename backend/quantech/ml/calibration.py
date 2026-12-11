"""Finite, portable three-class probability inference without pickle loading."""

from typing import Any

import lightgbm as lgb
import numpy as np
from numpy.typing import NDArray
from scipy.special import softmax


def apply_calibration(raw: NDArray[np.float64], parameters: dict[str, Any]) -> NDArray[np.float64]:
    raw = np.asarray(raw, dtype=float)
    temperature = float(parameters["temperature"])
    bias = np.asarray(parameters["bias"], dtype=float)
    if raw.ndim != 2 or raw.shape[1] != 3 or not np.isfinite(raw).all() or bias.shape != (3,) or not np.isfinite(bias).all() or not 0.05 <= temperature <= 20:
        raise ValueError("Invalid finite three-class logits or calibration parameters.")
    return np.asarray(softmax(raw / temperature + bias, axis=1), dtype=np.float64)


def portable_raw(model: dict[str, Any], features: Any) -> NDArray[np.float64]:
    if model["kind"] == "lightgbm":
        return np.asarray(lgb.Booster(model_str=model["text"]).predict(features, raw_score=True, num_threads=2), dtype=np.float64)
    if model["kind"] != "standardized_logistic":
        raise ValueError("Unsupported portable model.")
    scale = np.asarray(model["scale"], dtype=float)
    if not np.isfinite(scale).all() or (scale <= 0).any():
        raise ValueError("Invalid feature scaler.")
    standardized = (np.asarray(features) - np.asarray(model["mean"])) / scale
    raw = np.asarray(standardized @ np.asarray(model["coefficients"]).T + np.asarray(model["intercept"]), dtype=np.float64)
    if raw.ndim != 2 or raw.shape[1] != 3 or not np.isfinite(raw).all():
        raise ValueError("Invalid portable model margins.")
    return raw
