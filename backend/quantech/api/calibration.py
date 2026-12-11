"""Independent calibrated research candidate and honest final-evaluation status."""

import json
from typing import Any

import numpy as np
import pandas as pd
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from quantech.api.classifier import ClassifyRequest
from quantech.api.governance import governance_guard
from quantech.config import ROOT
from quantech.data.frozen import frozen_panel
from quantech.fingerprints import text_sha256
from quantech.ml.calibration import apply_calibration, portable_raw
from quantech.ml.features import FeatureEngine

router = APIRouter()


class CalibrationMetrics(BaseModel):
    date_weighted_log_loss: float
    date_weighted_brier: float
    macro_f1: float
    classwise_ece: float


class CalibrationComparison(CalibrationMetrics):
    model: str
    method: str


class CalibrationStatus(BaseModel):
    version: str
    as_of: str
    model_name: str
    calibration_method: str
    experimental: bool = True
    production_approved: bool = False
    base_training: dict[str, Any]
    calibration_data: dict[str, Any]
    volatility_cutoffs: list[float]
    selection: CalibrationComparison
    comparison: list[CalibrationComparison]
    retrospective_audit_status: str
    audit_identity: CalibrationMetrics
    audit_calibrated: CalibrationMetrics
    paired_uncertainty: dict[str, Any]
    final_evaluation: dict[str, Any]
    limitations: list[str]


class CalibratedClassification(BaseModel):
    version: str
    model_name: str
    as_of: str
    tier: str
    probabilities: dict[str, float]
    uncalibrated_probabilities: dict[str, float]
    volatility_cutoffs: list[float]
    calibration_method: str
    features: dict[str, float]
    experimental: bool = True
    production_approved: bool = False
    scope: str


def calibration_evidence() -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    folder = ROOT / "artifacts/calibration"
    try:
        model = json.loads((folder / "model.json").read_text(encoding="utf-8"))
        report = json.loads((folder / "report.json").read_text(encoding="utf-8"))
        protocol = json.loads((folder / "protocol.json").read_text(encoding="utf-8"))
        for relative, digest in {**model["input_hashes"], **protocol["input_hashes"]}.items():
            path = (ROOT / relative).resolve()
            if not path.is_relative_to(ROOT.resolve()) or not path.is_file() or text_sha256(path) != digest:
                raise ValueError("Candidate input fingerprint mismatch")
        if (text_sha256(folder / "model.json") != protocol["model_sha256"]
                or protocol["model_sha256"] != report["candidate_model_sha256"]
                or text_sha256(folder / "report.json") != protocol["report_sha256"]
                or model["input_hashes"] != report["input_hashes"]):
            raise ValueError("Candidate and protocol fingerprints differ")
        if model["production_approved"] or not model["experimental"]:
            raise ValueError("This candidate has no production approval")
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise HTTPException(503, detail={"code": "calibration_unavailable", "message": "Calibrated research evidence is missing, changed or not frozen."}) from exc
    return model, report, protocol


@router.get("/model/calibration", response_model=CalibrationStatus)
def calibration_status() -> CalibrationStatus:
    model, report, protocol = calibration_evidence()
    audit = report["retrospective_audit"]
    final = report["final_evaluation"]
    result_path = ROOT / "artifacts/calibration/final_result.json"
    if result_path.exists():
        try:
            final = json.loads(result_path.read_text(encoding="utf-8"))
            if (final["model_sha256"] != protocol["model_sha256"] or final["protocol_sha256"] != text_sha256(ROOT / "artifacts/calibration/protocol.json")
                    or final["status"] != "completed_prospective" or not final["untouched"]
                    or final["feature_sessions"] != protocol["required_feature_sessions"]):
                raise ValueError("Invalid completed final evaluation")
            CalibrationMetrics.model_validate(final["score"])
        except (OSError, ValueError, KeyError, TypeError) as exc:
            raise HTTPException(503, detail={"message": "Final evaluation result does not match the frozen protocol."}) from exc
    return CalibrationStatus(
        version=model["version"], as_of=model["as_of"], model_name=model["model_name"],
        calibration_method=model["calibration"]["method"], base_training=model["fit"], calibration_data=model["calibration_data"],
        volatility_cutoffs=model["thresholds"], selection=CalibrationComparison.model_validate(report["selection"]),
        comparison=[CalibrationComparison.model_validate(row) for row in report["comparison"]],
        retrospective_audit_status=audit["status"], audit_identity=CalibrationMetrics.model_validate(audit["identity"]),
        audit_calibrated=CalibrationMetrics.model_validate(audit["calibrated"]), paired_uncertainty=audit["paired_uncertainty"],
        final_evaluation={**final, "locked_at_utc": protocol["locked_at_utc"],
                          "feature_dates_after": protocol["feature_dates_after"],
                          "required_feature_sessions": protocol["required_feature_sessions"]}, limitations=report["limitations"])


@router.post("/portfolio/classify-calibrated", response_model=CalibratedClassification, dependencies=[Depends(governance_guard)])
def classify_calibrated(request: ClassifyRequest) -> CalibratedClassification:
    model, _, _ = calibration_evidence()
    if set(request.weights).difference(model["assets"]) or request.as_of and request.as_of.isoformat() != model["as_of"]:
        raise HTTPException(422, detail={"message": "Use the calibrated candidate's supported assets and dated snapshot."})
    prices, digest = frozen_panel()
    if digest != model["panel_sha256"]:
        raise HTTPException(409, detail={"message": "The candidate price panel has changed."})
    engine = FeatureEngine(prices[model["assets"]].pct_change(fill_method=None), prices["^NSEI"].pct_change(fill_method=None), prices["^INDIAVIX"])
    features = engine.compute_features(request.weights, [pd.Timestamp(model["as_of"])])[model["features"]]
    if features.isna().any(axis=None):
        raise HTTPException(422, detail={"message": "Incomplete candidate features."})
    raw = portable_raw(model["model"], features)
    probabilities = apply_calibration(raw, model["calibration"])[0]
    identity = apply_calibration(raw, {"temperature": 1, "bias": [0, 0, 0]})[0]
    names = ["Low", "Medium", "High"]
    return CalibratedClassification(version=model["version"], model_name=model["model_name"], as_of=model["as_of"],
                                    tier=names[int(np.argmax(probabilities))], probabilities=dict(zip(names, map(float, probabilities), strict=True)),
                                    uncalibrated_probabilities=dict(zip(names, map(float, identity), strict=True)),
                                    volatility_cutoffs=model["thresholds"], calibration_method=model["calibration"]["method"],
                                    features=features.iloc[0].to_dict(),
                                    scope="Separate research candidate. Legacy Tree SHAP/counterfactuals and saved strategy evidence use their recorded models. Production approval remains false. See model/calibration for final evaluation status.")
