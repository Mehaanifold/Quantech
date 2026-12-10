"""Foundation API. Research endpoints are added as their engines become available."""

import json

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from quantech.config import ROOT


class Health(BaseModel):
    status: str = "ok"
    version: str = "0.1.0"


class AuditStatus(BaseModel):
    available: bool
    report: str | None = None


app = FastAPI(title="QUANTECH", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["GET"],
    allow_headers=["*"],
)


@app.get("/health", response_model=Health)
def health() -> Health:
    return Health()


@app.get("/data/audit", response_model=AuditStatus)
def audit_status() -> AuditStatus:
    path = ROOT / "artifacts/data_audit.json"
    return AuditStatus(available=path.exists(), report=path.read_text() if path.exists() else None)


def export_contracts() -> None:
    """Snapshot OpenAPI and fixtures for frontend generation and contract tests."""
    folder = ROOT / "contracts"
    folder.mkdir(exist_ok=True)
    (folder / "openapi.json").write_text(json.dumps(app.openapi(), indent=2))
    (folder / "health.json").write_text(Health().model_dump_json(indent=2))
    (folder / "audit.json").write_text(AuditStatus(available=False).model_dump_json(indent=2))


if __name__ == "__main__":
    export_contracts()
