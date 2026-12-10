"""Portfolio × date samples with continuous, fully realized forward-volatility labels."""

from collections.abc import Mapping

import numpy as np
import pandas as pd

from quantech.ml.features import FeatureEngine


def generate_portfolios(assets: list[str], n: int = 300, seed: int = 42) -> dict[str, dict[str, float]]:
    if len(assets) < 3 or len(set(assets)) != len(assets) or n < 1:
        raise ValueError("Provide at least three unique assets and a positive portfolio count.")
    rng = np.random.default_rng(seed)
    vectors = [np.full(len(assets), 1 / len(assets))]
    for group in (["TCS.NS", "INFY.NS"], ["HDFCBANK.NS", "ICICIBANK.NS", "SBIN.NS"], ["GOLDBEES.NS"]):
        w = np.array([3.0 if name in group else 1.0 for name in assets])
        w /= w.sum()
        if w.max() <= 0.4:
            vectors.append(w)
    attempts = 0
    while len(vectors) < n:
        attempts += 1
        if attempts > 100000:
            raise ValueError("Unable to generate capped portfolios for this universe.")
        concentration = float(rng.choice([0.2, 0.5, 1.0, 3.0]))
        w = rng.dirichlet(np.full(len(assets), concentration))
        if w.max() <= 0.4:
            vectors.append(w)
    return {f"p{i:03d}": dict(zip(assets, map(float, w), strict=True)) for i, w in enumerate(vectors[:n])}


def build_dataset(
    engine: FeatureEngine, portfolios: Mapping[str, Mapping[str, float]],
    horizon: int = 20, stride: int = 5,
) -> pd.DataFrame:
    if horizon < 2 or stride < 1:
        raise ValueError("Horizon must be at least two sessions and stride positive.")
    calendar = engine.returns.index
    sampled = calendar[::stride]
    frames = []
    for portfolio_id, weights in portfolios.items():
        features = engine.compute_features(weights)
        returns = engine.portfolio_returns(weights)
        features["fwd_vol"] = returns.rolling(horizon, min_periods=horizon).std().shift(-horizon) * np.sqrt(252)
        features["label_end"] = pd.Series(calendar, index=calendar).shift(-horizon)
        features["portfolio_id"] = portfolio_id
        features["date"] = calendar
        frames.append(features.loc[sampled].dropna())
    if not frames:
        raise ValueError("Provide portfolios to build the dataset.")
    dataset = pd.concat(frames, ignore_index=True).sort_values(["date", "portfolio_id"]).reset_index(drop=True)
    if dataset.empty:
        raise ValueError("No complete feature/label windows survive the quality policy.")
    return dataset
