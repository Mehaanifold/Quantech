"""Train-only thresholds and preprocessing for baseline and ML comparisons."""

import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier
from sklearn.linear_model import LinearRegression, LogisticRegression
from sklearn.metrics import average_precision_score, confusion_matrix, f1_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from quantech.ml.features import MODEL_FEATURES
from quantech.ml.thresholds import fit_thresholds, label_volatility

MODEL_NAMES = ["Persistence", "HAR-RV", "EWMA", "Logistic regression", "LightGBM"]


def make_classifier(name: str, seed: int = 42):
    if name == "Logistic regression":
        return make_pipeline(StandardScaler(), LogisticRegression(
            class_weight="balanced", max_iter=2000, random_state=seed))
    if name == "LightGBM":
        return LGBMClassifier(
            n_estimators=300, max_depth=4, num_leaves=15, learning_rate=0.05,
            class_weight="balanced", random_state=seed, n_jobs=2, verbosity=-1,
            deterministic=True, force_col_wise=True,
        )
    raise ValueError(f"Unknown classifier {name}")


def score_predictions(truth: np.ndarray, prediction: np.ndarray, probabilities=None) -> dict:
    result = {
        "macro_f1": float(f1_score(truth, prediction, labels=[0, 1, 2], average="macro", zero_division=0)),
        "confusion_matrix": confusion_matrix(truth, prediction, labels=[0, 1, 2]).tolist(),
        "two_tier_error_share": float((np.abs(truth - prediction) == 2).mean()),
        "multiclass_brier": None, "per_class_pr_auc": None, "high_reliability": None,
    }
    if probabilities is not None:
        actual = np.eye(3)[truth]
        result["multiclass_brier"] = float(np.mean(np.sum((probabilities - actual) ** 2, axis=1)))
        result["per_class_pr_auc"] = [
            float(average_precision_score(actual[:, i], probabilities[:, i])) if actual[:, i].any() else None
            for i in range(3)
        ]
        bins = np.minimum((probabilities[:, 2] * 5).astype(int), 4)
        result["high_reliability"] = [
            {"bin": i, "count": int((bins == i).sum()),
             "mean_probability": float(probabilities[bins == i, 2].mean()),
             "observed_frequency": float((truth[bins == i] == 2).mean())}
            for i in range(5) if (bins == i).any()
        ]
    return result


def evaluate_model(
    name: str, train: pd.DataFrame, test: pd.DataFrame,
    features: list[str] = MODEL_FEATURES, absolute_thresholds: bool = False,
) -> tuple[dict, object | None, np.ndarray]:
    thresholds = np.array([0.10, 0.18]) if absolute_thresholds else fit_thresholds(train.fwd_vol.to_numpy())
    y_train = label_volatility(train.fwd_vol.to_numpy(), thresholds)
    y_test = label_volatility(test.fwd_vol.to_numpy(), thresholds)
    model = None
    probabilities = None
    if name in ("Persistence", "EWMA"):
        forecast = test["vol_20" if name == "Persistence" else "ewma_vol"].to_numpy()
        prediction = label_volatility(forecast, thresholds)
    elif name == "HAR-RV":
        columns = ["vol_1", "vol_5", "vol_22"]
        model = LinearRegression().fit(train[columns], train.fwd_vol)
        prediction = label_volatility(np.maximum(0, model.predict(test[columns])), thresholds)
    else:
        if len(np.unique(y_train)) < 2:
            raise ValueError("Classifier training requires at least two risk classes.")
        model = make_classifier(name)
        model.fit(train[features], y_train)
        raw = model.predict_proba(test[features])
        probabilities = np.zeros((len(test), 3))
        probabilities[:, model.classes_.astype(int)] = raw
        prediction = probabilities.argmax(axis=1)
    scores = score_predictions(y_test, prediction, probabilities)
    scores["thresholds"] = thresholds.tolist()
    return scores, model, thresholds
