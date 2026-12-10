"""Offline experimental volatility classification and raw-margin explanations."""

import json
import hashlib
from datetime import date
from functools import lru_cache
from threading import RLock
from typing import Annotated, Any, Literal

import lightgbm as lgb
import numpy as np
import pandas as pd
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator

from quantech.config import ROOT
from quantech.explain.shap_values import local_explanation, tree_explanations
from quantech.fingerprints import text_sha256
from quantech.ml.features import FeatureEngine
from quantech.api.governance import governance_guard

router = APIRouter()
Tier = Literal["Low", "Medium", "High"]


class ClassifyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    weights: dict[str, Annotated[float, Field(ge=0)]] = Field(min_length=1, max_length=25)
    as_of: date | None = None

    @model_validator(mode="after")
    def normalized(self) -> "ClassifyRequest":
        if not np.isfinite(sum(self.weights.values())) or not np.isclose(sum(self.weights.values()), 1, rtol=0, atol=1e-8):
            raise ValueError("Portfolio weights must sum to one.")
        return self


class Contribution(BaseModel):
    feature: str
    label: str
    value: float
    contribution: float


class Explanation(BaseModel):
    class_name: Tier
    base_value: float
    raw_score: float
    additivity_error: float
    units: Literal["raw_margin"]
    contributions: list[Contribution]
    narrative: str


class Classification(BaseModel):
    as_of: date
    model_version: str
    model_name: str
    experimental: bool
    production_approved: bool
    tier: Tier
    probabilities: dict[str, float]
    annualized_volatility_cutoffs: list[float]
    features: dict[str, float]
    probability_calibration: str
    predicted_explanation: Explanation
    high_explanation: Explanation
    limitations: list[str]


class ClassifierStatus(BaseModel):
    version: str
    model_name: str
    as_of: date
    label_data_through: date
    training_feature_start: date
    training_feature_end: date
    experimental: bool
    production_approved: bool
    assets: list[str]
    example_weights: dict[str, float]
    annualized_volatility_cutoffs: list[float]
    probability_calibration: str
    limitations: list[str]


class GlobalContribution(BaseModel):
    feature: str
    label: str
    mean_absolute_shap: float


class GlobalShap(BaseModel):
    units: str
    sample_rows: int
    purpose: str
    classes: dict[str, list[GlobalContribution]]


class ClassifierMetadata(ClassifierStatus):
    input_hashes: dict[str, str]
    features: list[str]
    classes: list[str]
    model_sha256: str
    panel_sha256: str
    global_shap_sha256: str


def _metadata() -> dict[str, Any]:
    folder = ROOT / "artifacts/classifier"
    try:
        metadata = ClassifierMetadata.model_validate_json((folder / "metadata.json").read_text()).model_dump(mode="json")
    except (OSError, ValueError) as exc:
        raise HTTPException(503, detail={"code": "classifier_missing", "message": "Build the offline classifier artifacts first."}) from exc
    expected = {ROOT / key: digest for key, digest in metadata["input_hashes"].items()}
    expected.update({
        folder / "model.txt": metadata["model_sha256"],
        folder / "prices.json": metadata["panel_sha256"],
        folder / "shap_global.json": metadata["global_shap_sha256"],
    })
    if any(not path.exists() or text_sha256(path) != digest for path, digest in expected.items()):
        raise HTTPException(409, detail={"code": "stale_classifier", "message": "Rebuild classifier artifacts for the current inputs."})
    return metadata


_runtime_lock = RLock()


def _runtime(folder: str, model_hash: str, panel_hash: str,
             assets: tuple[str, ...], features: tuple[str, ...]) -> tuple[Any, FeatureEngine]:
    # Serialize cold cache lookup and construction, preventing duplicate model
    # parsing when several dashboard requests arrive together.
    with _runtime_lock:
        return _cached_runtime(folder, model_hash, panel_hash, assets, features)


@lru_cache(maxsize=2)
def _cached_runtime(folder: str, model_hash: str, panel_hash: str,
                    assets: tuple[str, ...], features: tuple[str, ...]) -> tuple[Any, FeatureEngine]:
    # Cache identity includes both artifact hashes, so a rebuild replaces runtime state.
    from pathlib import Path

    root = Path(folder)
    model_text = (root / "model.txt").read_text()
    panel_text = (root / "prices.json").read_text()
    if (hashlib.sha256(model_text.encode()).hexdigest() != model_hash
            or hashlib.sha256(panel_text.encode()).hexdigest() != panel_hash):
        raise HTTPException(409, detail={"code": "classifier_rebuilding", "message": "Classifier artifacts changed during loading. Retry after the rebuild."})
    model = lgb.Booster(model_str=model_text)
    if model.feature_name() != list(features):
        raise ValueError("Classifier feature order differs from model metadata.")
    panel = json.loads(panel_text)
    prices = pd.DataFrame(panel["values"], index=pd.to_datetime(panel["sessions"]), columns=panel["columns"], dtype=float)
    engine = FeatureEngine(prices[list(assets)].pct_change(fill_method=None),
                           prices["^NSEI"].pct_change(fill_method=None), prices["^INDIAVIX"])
    return model, engine


@router.get("/model/status", response_model=ClassifierStatus)
def classifier_status() -> ClassifierStatus:
    return ClassifierStatus.model_validate(_metadata())


@router.get("/model/shap-global", response_model=GlobalShap)
def shap_global() -> GlobalShap:
    _metadata()
    return GlobalShap.model_validate_json((ROOT / "artifacts/classifier/shap_global.json").read_text())


@router.post("/portfolio/classify", response_model=Classification, dependencies=[Depends(governance_guard)])
def classify(request: ClassifyRequest) -> Classification:
    metadata = _metadata()
    unknown = sorted(set(request.weights).difference(metadata["assets"]))
    if unknown:
        raise HTTPException(422, detail={"code": "unsupported_classifier_assets", "message": "Unsupported classifier holdings: " + ", ".join(unknown)})
    cutoff = request.as_of.isoformat() if request.as_of else metadata["as_of"]
    if cutoff != metadata["as_of"]:
        raise HTTPException(422, detail={"code": "unsupported_classifier_date", "message": "This model snapshot supports " + metadata["as_of"] + ". Historical evaluation uses purged fold models."})
    try:
        model, engine = _runtime(str(ROOT / "artifacts/classifier"), metadata["model_sha256"], metadata["panel_sha256"],
                                 tuple(metadata["assets"]), tuple(metadata["features"]))
    except ValueError as exc:
        raise HTTPException(503, detail={"code": "invalid_classifier", "message": "Classifier artifacts need rebuilding."}) from exc
    weights = {asset: request.weights.get(asset, 0.0) for asset in metadata["assets"]}
    features = engine.compute_features(weights, [pd.Timestamp(cutoff)])[metadata["features"]]
    if features.isna().any(axis=None):
        raise HTTPException(422, detail={"code": "incomplete_features", "message": "The requested holdings lack a complete trailing feature window."})
    values, bases, raw = tree_explanations(model, features)
    scores = raw[0] - raw[0].max()
    probabilities = np.exp(scores) / np.exp(scores).sum()
    predicted = int(probabilities.argmax())
    return Classification(
        as_of=date.fromisoformat(cutoff), model_version=metadata["version"], model_name=metadata["model_name"],
        experimental=True, production_approved=False, tier=metadata["classes"][predicted],
        probabilities=dict(zip(metadata["classes"], map(float, probabilities), strict=True)),
        annualized_volatility_cutoffs=metadata["annualized_volatility_cutoffs"],
        features=features.iloc[0].to_dict(), probability_calibration=metadata["probability_calibration"],
        predicted_explanation=Explanation.model_validate(local_explanation(values, bases, raw, features, predicted)),
        high_explanation=Explanation.model_validate(local_explanation(values, bases, raw, features, 2)),
        limitations=metadata["limitations"],
    )
