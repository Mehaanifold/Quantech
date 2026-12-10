"""Typed offline risk-report contracts and artifact validation."""

import json
from datetime import date
from pathlib import Path

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from quantech.fingerprints import text_sha256
from quantech.config import ROOT


class Metrics(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    observations: int
    annualized_return: float
    annualized_volatility: float | None
    sharpe: float | None
    sortino: float | None
    max_drawdown: float
    calmar: float | None
    historical_var: float
    historical_cvar: float
    normal_var: float | None
    normal_cvar: float | None


class BenchmarkMetrics(BaseModel):
    beta: float | None
    jensen_alpha: float | None
    tracking_error: float
    information_ratio: float | None
    up_capture: float | None
    down_capture: float | None


class RiskConfig(BaseModel):
    annualization: int
    risk_free_annual: float
    confidence: float


class RiskWindow(BaseModel):
    start: date
    end: date
    observations: int
    portfolio: Metrics
    benchmark_comparison: BenchmarkMetrics


class RiskReport(BaseModel):
    input_hashes: dict[str, str]
    purpose: str
    manifest_sha256: str
    quality_policy_sha256: str
    start: date
    end: date
    omitted_return_sessions: int
    weights: dict[str, float]
    config: RiskConfig
    portfolio: Metrics
    benchmark_comparison: BenchmarkMetrics
    per_asset: dict[str, Metrics]
    contiguous_window_reports: list[RiskWindow] = Field(min_length=1)
    normal_tail_caveat: str


class ValidationCheck(BaseModel):
    name: str
    status: str
    detail: str


class StructuralCheck(BaseModel):
    schema_errors: list[str]
    duplicate_dates: list[str]
    ordered: bool
    invalid_price_dates: list[str]
    invalid_volume_dates: list[str]
    zero_volume_dates: list[str]
    missing_expected_dates: list[str]
    unexpected_dates: list[str]
    structurally_valid: bool


class InstrumentCheck(StructuralCheck):
    nse_2026: StructuralCheck


class ValidationReport(BaseModel):
    input_hashes: dict[str, str]
    manifest_sha256: str
    policy_sha256: str
    return_universe_ready: bool
    unresolved: list[str]
    checks: list[ValidationCheck]
    instrument_checks: dict[str, InstrumentCheck]


router = APIRouter()


def _artifact(name: str) -> str:
    path = ROOT / "artifacts" / name
    if not path.exists():
        raise HTTPException(503, detail={"code": "artifact_missing", "message": "Build the offline research reports first."})
    raw = path.read_text()
    data = json.loads(raw)
    for source, digest in data.get("input_hashes", {}).items():
        if not (ROOT / source).exists() or text_sha256(ROOT / source) != digest:
            raise HTTPException(409, detail={"code": "stale_artifact", "message": "Rebuild research reports for the current inputs."})
    for key, source in (
        ("manifest_sha256", "data/manifest.json"),
        ("quality_policy_sha256" if name == "risk_report.json" else "policy_sha256",
         "config/data_quality.yaml"),
    ):
        if not (ROOT / source).exists() or data.get(key) != text_sha256(ROOT / source):
            raise HTTPException(409, detail={"code": "stale_artifact", "message": "Rebuild research reports for the current snapshot and policy."})
    return raw


@router.get("/risk/report", response_model=RiskReport)
def risk_report() -> RiskReport:
    return RiskReport.model_validate_json(_artifact("risk_report.json"))


@router.get("/data/validation", response_model=ValidationReport)
def validation_report() -> ValidationReport:
    return ValidationReport.model_validate_json(_artifact("data_quality.json"))


def export_risk_contracts(folder: Path) -> None:
    # Generated fixtures use the committed, reproducible real-data reports.
    (folder / "risk.json").write_text(
        RiskReport.model_validate_json((ROOT / "artifacts/risk_report.json").read_text()).model_dump_json(indent=2))
    (folder / "validation.json").write_text(
        ValidationReport.model_validate_json((ROOT / "artifacts/data_quality.json").read_text()).model_dump_json(indent=2))
