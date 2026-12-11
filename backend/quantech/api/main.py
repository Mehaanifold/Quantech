"""Foundation API. Research endpoints are added as their engines become available."""

import json
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from quantech.config import ROOT
from quantech.api.risk import export_risk_contracts, router
from quantech.api.tools import export_tool_contracts, router as tools_router
from quantech.api.classifier import router as classifier_router
from quantech.api.rebalancing import router as rebalancing_router
from quantech.api.backtest import router as backtest_router
from quantech.api.portfolios import router as portfolios_router
from quantech.api.phase8 import router as phase8_router
from quantech.api.governance import router as governance_router
from quantech.release import verify_bundle
from quantech.api.calibration import router as calibration_router


class Health(BaseModel):
    status: str = "ok"
    version: str = "0.1.0"


class AuditStatus(BaseModel):
    available: bool
    report: str | None = None


app = FastAPI(title="QUANTECH", version="0.1.0")
app.include_router(router)
app.include_router(tools_router)
app.include_router(classifier_router)
app.include_router(rebalancing_router)
app.include_router(backtest_router)
app.include_router(portfolios_router)
app.include_router(phase8_router)
app.include_router(governance_router)
app.include_router(calibration_router)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
    expose_headers=["X-Quantech-Policy-Version", "X-Quantech-Policy-Sha256", "X-Quantech-Assessment-Id", "X-Quantech-Governance-Status"],
)


@app.exception_handler(RequestValidationError)
async def invalid_request(_request: Request, exc: RequestValidationError) -> JSONResponse:
    # Nonfinite rejected inputs cannot be echoed into a standards-compliant JSON response.
    return JSONResponse(status_code=422, content={
        "detail": [{"loc": list(error["loc"]), "msg": error["msg"], "type": error["type"]}
                   for error in exc.errors()],
    })


@app.get("/health", response_model=Health)
def health() -> Health:
    return Health()


@app.get("/ready", response_model=None)
def readiness() -> JSONResponse:
    """Readiness checks frozen bundle integrity; governance assesses live trust."""
    result = verify_bundle()
    return JSONResponse(result, status_code=200 if result["status"] == "ready" else 503)


@app.get("/data/audit", response_model=AuditStatus)
def audit_status() -> AuditStatus:
    path = ROOT / "artifacts/data_audit.json"
    return AuditStatus(available=path.exists(), report=path.read_text() if path.exists() else None)


def _example_precision(value: Any) -> Any:
    """Canonical example serialization across native BLAS implementations."""
    if isinstance(value, float):
        return round(value, 12)
    if isinstance(value, dict):
        return {key: _example_precision(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_example_precision(item) for item in value]
    return value


def export_contracts() -> None:
    """Snapshot OpenAPI and fixtures for frontend generation and contract tests."""
    folder = ROOT / "contracts"
    folder.mkdir(exist_ok=True)
    (folder / "openapi.json").write_text(json.dumps(app.openapi(), indent=2))
    (folder / "health.json").write_text(Health().model_dump_json(indent=2))
    (folder / "audit.json").write_text(AuditStatus(available=False).model_dump_json(indent=2))
    export_risk_contracts(folder)
    export_tool_contracts(folder)
    from quantech.api.classifier import Classification, ClassifierStatus, GlobalShap
    source = ROOT / "artifacts/classifier"
    (folder / "classifier_status.json").write_text(ClassifierStatus.model_validate_json(
        (source / "metadata.json").read_text()).model_dump_json(indent=2))
    (folder / "classify.json").write_text(Classification.model_validate_json(
        (source / "example.json").read_text()).model_dump_json(indent=2))
    (folder / "shap_global.json").write_text(GlobalShap.model_validate_json(
        (source / "shap_global.json").read_text()).model_dump_json(indent=2))
    from quantech.api.portfolios import entry_options
    (folder / "portfolio_entry_options.json").write_text(entry_options().model_dump_json(indent=2), encoding="utf-8")
    from quantech.api.phase8 import research_options
    (folder / "research_options.json").write_text(research_options().model_dump_json(indent=2), encoding="utf-8")
    from quantech.api.calibration import calibration_status, classify_calibrated
    from quantech.api.classifier import ClassifyRequest
    metadata = json.loads((source / "metadata.json").read_text())
    (folder / "calibration_status.json").write_text(calibration_status().model_dump_json(indent=2), encoding="utf-8")
    (folder / "classify_calibrated.json").write_text(json.dumps(_example_precision(classify_calibrated(
        ClassifyRequest(weights=metadata["example_weights"])).model_dump(mode="json")), indent=2, allow_nan=False), encoding="utf-8")


if __name__ == "__main__":
    export_contracts()
