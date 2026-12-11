"""Date-separated calibration, with frozen base thresholds and portable inference."""


import numpy as np
import pandas as pd
from scipy.optimize import minimize
from scipy.special import logsumexp

from quantech.ml.calibration import apply_calibration

from quantech.ml.evaluation import make_classifier, score_predictions
from quantech.ml.features import MODEL_FEATURES
from quantech.ml.thresholds import fit_thresholds, label_volatility


def date_weights(dates) -> np.ndarray:
    dates = pd.Series(np.asarray(dates))
    if dates.empty or dates.isna().any():
        raise ValueError("Date weighting needs nonempty known feature dates.")
    counts = dates.map(dates.value_counts()).to_numpy(dtype=float)
    return 1 / counts / dates.nunique()


def calibration_split(data: pd.DataFrame, calendar: pd.DatetimeIndex, fraction=0.25,
                      embargo=20, min_fit_dates=10, min_calibration_dates=10):
    if not 0 < fraction < 1 or embargo < 20:
        raise ValueError("Calibration requires a fractional tail and at least 20 embargo sessions.")
    dates = pd.DatetimeIndex(data.date.unique()).sort_values()
    if len(dates) < 2 or dates.hasnans or min_fit_dates < 1 or min_calibration_dates < 1:
        raise ValueError("Calibration requires known feature dates and positive sample minima.")
    boundary = dates[int(len(dates) * (1 - fraction))]
    positions = calendar.get_indexer(pd.DatetimeIndex(data.date))
    ends = calendar.get_indexer(pd.DatetimeIndex(data.label_end))
    start = calendar.get_indexer([boundary])[0]
    if calendar.has_duplicates or not calendar.is_monotonic_increasing or (positions < 0).any() or (ends < positions + 20).any() or start < embargo:
        raise ValueError("Training/calibration labels require a valid realized session calendar.")
    fit = data.loc[ends < start - embargo].copy()
    calibration = data.loc[data.date >= boundary].copy()
    if fit.date.nunique() < min_fit_dates or calibration.date.nunique() < min_calibration_dates:
        raise ValueError("Insufficient purged fit or calibration dates.")
    return fit, calibration


def fit_calibrator(raw: np.ndarray, truth: np.ndarray, dates, method: str, penalty=0.001) -> dict:
    if method not in ("identity", "temperature", "temperature_bias") or penalty < 0:
        raise ValueError("Unsupported calibration method or penalty.")
    raw = np.asarray(raw, dtype=float)
    truth = np.asarray(truth)
    apply_calibration(raw, {"temperature": 1, "bias": [0, 0, 0]})
    if len(raw) != len(truth) or len(raw) != len(dates) or not np.array_equal(np.unique(truth), [0, 1, 2]):
        raise ValueError("Calibration needs aligned observations from all three classes.")
    if method == "identity":
        return {"method": method, "temperature": 1.0, "bias": [0.0, 0.0, 0.0], "converged": True}
    weights = date_weights(dates)
    one_hot = np.eye(3)[truth.astype(int)]

    def objective(theta):
        temperature = np.exp(theta[0])
        bias = np.array([theta[1], theta[2], -theta[1] - theta[2]]) if len(theta) == 3 else np.zeros(3)
        scores = raw / temperature + bias
        log_probabilities = scores - logsumexp(scores, axis=1, keepdims=True)
        difference = (np.exp(log_probabilities) - one_hot) * weights[:, None]
        loss = -float(np.sum(weights[:, None] * one_hot * log_probabilities)) + penalty * float(bias @ bias)
        gradient = [float(np.sum(difference * (-raw / temperature)))]
        if len(theta) == 3:
            sums = difference.sum(axis=0)
            gradient.extend([float(sums[0] - sums[2] + 2 * penalty * (bias[0] - bias[2])),
                             float(sums[1] - sums[2] + 2 * penalty * (bias[1] - bias[2]))])
        return loss, np.array(gradient)

    count = 3 if method == "temperature_bias" else 1
    result = minimize(objective, np.zeros(count), method="L-BFGS-B", jac=True,
                      bounds=[(np.log(0.05), np.log(20))] + [(-8, 8)] * (count - 1),
                      options={"maxiter": 1000, "ftol": 1e-12, "gtol": 1e-8})
    if not result.success or not np.isfinite(result.fun):
        raise ValueError("Calibration optimization did not converge: " + str(result.message))
    bias = [float(result.x[1]), float(result.x[2]), float(-result.x[1] - result.x[2])] if count == 3 else [0.0] * 3
    return {"method": method, "temperature": float(np.exp(result.x[0])), "bias": bias, "converged": True}


def probability_metrics(truth, probabilities, dates, bins=10) -> dict:
    probabilities = np.asarray(probabilities)
    truth = np.asarray(truth, dtype=int)
    if not len(truth) or len(dates) != len(truth) or not np.isin(truth, [0, 1, 2]).all() or bins < 1 or probabilities.shape != (len(truth), 3) or not np.isfinite(probabilities).all() or (probabilities < 0).any() or not np.allclose(probabilities.sum(axis=1), 1):
        raise ValueError("Metrics need normalized three-class probabilities.")
    weights = date_weights(dates)
    actual = np.eye(3)[truth]
    result = score_predictions(truth, probabilities.argmax(axis=1), probabilities)
    result["date_weighted_log_loss"] = float(-np.sum(weights * np.log(np.clip(probabilities[np.arange(len(truth)), truth], 1e-15, 1))))
    result["date_weighted_brier"] = float(np.sum(weights * np.sum((probabilities - actual) ** 2, axis=1)))
    reliability = []
    for cls in range(3):
        assigned = np.minimum((probabilities[:, cls] * bins).astype(int), bins - 1)
        for index in range(bins):
            mask = assigned == index
            if not mask.any():
                continue
            mass = float(weights[mask].sum())
            reliability.append({"class": cls, "bin": index, "rows": int(mask.sum()), "date_weight": mass,
                                "mean_probability": float(np.average(probabilities[mask, cls], weights=weights[mask])),
                                "observed_frequency": float(np.average(actual[mask, cls], weights=weights[mask]))})
    result["classwise_ece"] = float(sum(row["date_weight"] * abs(row["mean_probability"] - row["observed_frequency"]) for row in reliability) / 3)
    result["reliability"] = reliability
    return result


def fit_base(name, fit, seed=42):
    thresholds = fit_thresholds(fit.fwd_vol.to_numpy())
    model = make_classifier(name, seed)
    model.fit(fit[MODEL_FEATURES], label_volatility(fit.fwd_vol.to_numpy(), thresholds))
    if not np.array_equal(model.classes_, [0, 1, 2]):
        raise ValueError("Base model needs all three volatility classes.")
    return model, thresholds


def raw_margins(model, name, features):
    return np.asarray(model.booster_.predict(features, raw_score=True, num_threads=2) if name == "LightGBM" else model.decision_function(features))


def portable_model(model, name) -> dict:
    if name == "LightGBM":
        return {"kind": "lightgbm", "text": model.booster_.model_to_string()}
    scaler, classifier = model.steps[0][1], model.steps[1][1]
    return {"kind": "standardized_logistic", "mean": scaler.mean_.tolist(), "scale": scaler.scale_.tolist(),
            "coefficients": classifier.coef_.tolist(), "intercept": classifier.intercept_.tolist()}




def paired_probability_intervals(truth, before, after, dates, calendar, settings, stride=5):
    """Paired date blocks within contiguous eligible episodes; never bridge quality gaps."""
    losses = pd.DataFrame({"date": dates, "log_loss": -np.log(np.clip(after[np.arange(len(truth)), truth], 1e-15, 1))
                           + np.log(np.clip(before[np.arange(len(truth)), truth], 1e-15, 1)),
                           "brier": ((after - np.eye(3)[truth]) ** 2).sum(axis=1) - ((before - np.eye(3)[truth]) ** 2).sum(axis=1)})
    grouped = losses.groupby("date").mean().sort_index()
    positions = calendar.get_indexer(grouped.index)
    segments = np.split(np.arange(len(grouped)), np.flatnonzero(np.diff(positions) > stride) + 1)
    rng = np.random.default_rng(settings["seed"])
    samples = []
    for _ in range(settings["bootstrap_samples"]):
        indices = []
        for segment in segments:
            block = min(settings["bootstrap_block_feature_dates"], len(segment))
            starts = rng.integers(0, len(segment) - block + 1, size=int(np.ceil(len(segment) / block)))
            indices.extend(np.concatenate([segment[start:start + block] for start in starts])[:len(segment)])
        samples.append(grouped.iloc[indices].mean().to_numpy())
    return {"measure": "calibrated minus same-base identity; negative favors calibration",
            "method": "paired moving blocks of feature dates, stratified by contiguous quality episode",
            "block_feature_dates": settings["bootstrap_block_feature_dates"], "samples": settings["bootstrap_samples"],
            "episodes": len(segments), "date_count": len(grouped),
            "intervals_95": {key: np.quantile(np.asarray(samples)[:, i], [0.025, 0.975]).tolist()
                             for i, key in enumerate(grouped.columns)}}

