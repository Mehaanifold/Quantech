"""Shared reviewed allocation context and batched causal model scoring."""

from collections.abc import Mapping
from typing import Any
from functools import lru_cache

import numpy as np
import yaml

from quantech.allocation.optimizers import shrunk_covariance
from quantech.api.classifier import _metadata, _runtime
from quantech.config import ROOT
from quantech.ml.features import FeatureEngine
from quantech.risk.metrics import risk_metrics


def context() -> tuple[dict[str, Any], Any, FeatureEngine, np.ndarray, np.ndarray, list[str]]:
    metadata = _metadata()
    model, engine = _runtime(str(ROOT / "artifacts/classifier"), metadata["model_sha256"], metadata["panel_sha256"],
                             tuple(metadata["assets"]), tuple(metadata["features"]))
    covariance, sectors, names = _allocation_inputs(engine, (ROOT / "config/scenarios.yaml").read_text())
    return metadata, model, engine, covariance, sectors, names


@lru_cache(maxsize=2)
def _allocation_inputs(engine: FeatureEngine, grouping_text: str) -> tuple[np.ndarray, np.ndarray, list[str]]:
    covariance = shrunk_covariance(engine.returns.tail(252))
    grouping = yaml.safe_load(grouping_text)
    assets = list(engine.returns.columns)
    names = sorted({sector for asset in assets for sector in grouping["holdings"][asset]})
    sectors = np.array([[grouping["holdings"][asset].get(sector, 0) for asset in assets]
                        for sector in names])
    return covariance, sectors, names


class BatchPredictor:
    """Cache candidate features and score the whole beam with one native prediction.

    Trailing returns are fixed-weight daily rebalanced paths, matching FeatureEngine.
    FeatureEngine supplies the shared feature calculation for every candidate.
    """

    def __init__(self, metadata: dict[str, Any], model: Any, engine: FeatureEngine) -> None:
        self.metadata = metadata
        self.model = model
        self.engine = engine
        self.cache: dict[tuple[float, ...], np.ndarray] = {}
        self.features: dict[tuple[float, ...], dict[str, float]] = {}

    def __call__(self, matrix: np.ndarray) -> np.ndarray:
        keys = [tuple(np.round(w, 12)) for w in matrix]
        missing = {}
        for key, weights in zip(keys, matrix, strict=True):
            if key not in self.cache:
                missing[key] = weights
        if missing:
            rows = self.engine.compute_latest_features_batch(np.array(list(missing.values())))[self.metadata["features"]]
            if rows.isna().any(axis=None):
                raise ValueError("Candidate lacks a complete causal feature window.")
            for key, (_, row) in zip(missing, rows.iterrows(), strict=True):
                self.features[key] = row.to_dict()
            raw = np.asarray(self.model.predict(rows, raw_score=True, num_threads=2))
            raw -= raw.max(axis=1, keepdims=True)
            probability = np.exp(raw)
            probability /= probability.sum(axis=1, keepdims=True)
            for key, row in zip(missing, probability, strict=True):
                self.cache[key] = row
        return np.array([self.cache[key] for key in keys])


def weights_array(weights: Mapping[str, float], assets: list[str]) -> np.ndarray:
    unknown = set(weights).difference(assets)
    if unknown:
        raise ValueError("Unsupported assets: " + ", ".join(sorted(unknown)))
    return np.array([weights.get(asset, 0) for asset in assets], dtype=float)


def portfolio_summary(weights: np.ndarray, engine: FeatureEngine, assets: list[str],
                      covariance: np.ndarray) -> dict[str, float]:
    returns = engine.portfolio_returns(dict(zip(assets, map(float, weights), strict=True))).tail(252)
    metrics = risk_metrics(returns)
    return {
        "trailing_annualized_return": float(np.prod(1 + returns) ** (252 / len(returns)) - 1),
        "trailing_realized_volatility": float(returns.std() * np.sqrt(252)),
        "estimated_volatility": float(np.sqrt(weights @ covariance @ weights * 252)),
        "historical_cvar": float(metrics["historical_cvar"]),
    }
