"""Deterministic controls that test the validation procedure independently of markets."""

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score

from quantech.validation.splitters import PurgedWalkForward, naive_shuffled_kfold


def run_controls(seed: int = 42) -> dict:
    rng = np.random.default_rng(seed)
    calendar = pd.bdate_range("2000-01-01", periods=1000)
    dates = np.repeat(calendar[:-20], 8)
    samples = pd.DataFrame({"date": dates})
    features = rng.normal(size=(len(samples), 5))
    labels = rng.integers(0, 3, len(samples))
    splitter = PurgedWalkForward(n_splits=4, min_train_days=150)
    chance = []
    for train, test in splitter.split(samples, calendar):
        model = LogisticRegression(max_iter=1000).fit(features[train], labels[train])
        chance.append(float(f1_score(labels[test], model.predict(features[test]), average="macro")))

    # Simulated persistent volatility and an observable date fingerprint shared
    # across portfolios expose the row-split memorization failure mode.
    state = np.empty(len(calendar), dtype=int)
    state[0] = 1
    for i in range(1, len(calendar)):
        state[i] = state[i - 1] if rng.random() < 0.97 else rng.integers(0, 3)
    returns = rng.normal(size=len(calendar)) * np.array([0.004, 0.012, 0.03])[state]
    forward = pd.Series(returns).rolling(20).std().shift(-20).to_numpy()[:-20] * np.sqrt(252)
    tiers = np.searchsorted([0.12, 0.30], forward)
    fingerprint = rng.uniform(size=len(calendar) - 20)
    x = np.repeat(fingerprint, 8).reshape(-1, 1)
    y = np.repeat(tiers, 8)
    scores = {}
    for name, folds in (
        ("purged", splitter.split(samples, calendar)),
        ("naive", naive_shuffled_kfold(samples, 4, seed)),
    ):
        values = []
        for train, test in folds:
            model = RandomForestClassifier(n_estimators=60, random_state=seed, n_jobs=2)
            model.fit(x[train], y[train])
            values.append(float(f1_score(y[test], model.predict(x[test]), labels=[0, 1, 2], average="macro", zero_division=0)))
        scores[name] = values
    return {
        "seed": seed, "shuffled_label_macro_f1": chance,
        "shuffled_label_mean": float(np.mean(chance)), "chance_tolerance": 0.08,
        "synthetic_persistent_volatility": scores,
        "demo_description": "Crafted date-fingerprint memorization demo on simulated persistent-volatility labels; no real market observations.",
    }
