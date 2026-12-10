import numpy as np
import pandas as pd
import pytest

from quantech.ml.evaluation import evaluate_model
from quantech.ml.features import MODEL_FEATURES
from quantech.ml.thresholds import fit_thresholds
from quantech.validation.controls import run_controls


def test_controls_hold_chance_and_demonstrate_date_leakage():
    controls = run_controls()
    assert abs(controls["shuffled_label_mean"] - 1 / 3) < controls["chance_tolerance"]
    demo = controls["synthetic_persistent_volatility"]
    assert np.mean(demo["naive"]) > np.mean(demo["purged"]) + 0.15


def test_preprocessing_thresholds_and_probabilities_fit_on_train_only():
    rng = np.random.default_rng(12)
    train = pd.DataFrame(rng.normal(size=(240, len(MODEL_FEATURES))), columns=MODEL_FEATURES)
    train["fwd_vol"] = np.linspace(0.05, 0.4, len(train))
    test = train.iloc[:20].copy()
    test[MODEL_FEATURES] += 100
    test["fwd_vol"] = 100
    score, model, thresholds = evaluate_model("Logistic regression", train, test)
    assert thresholds == pytest.approx(fit_thresholds(train.fwd_vol.to_numpy()))
    assert model.named_steps["standardscaler"].mean_ == pytest.approx(train[MODEL_FEATURES].mean().to_numpy())
    assert np.isfinite(score["multiclass_brier"])
    assert model.predict_proba(test[MODEL_FEATURES]).sum(axis=1) == pytest.approx(np.ones(len(test)))
