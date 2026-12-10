import json

from fastapi.testclient import TestClient

from quantech.api.main import AuditStatus, app
from quantech.config import ROOT


def test_health_contract():
    response = TestClient(app).get("/health")
    assert response.status_code == 200
    assert response.json() == json.loads((ROOT / "contracts/health.json").read_text())


def test_audit_contract():
    response = TestClient(app).get("/data/audit")
    assert response.status_code == 200
    AuditStatus.model_validate(response.json())
    assert set(response.json()) == set(json.loads((ROOT / "contracts/audit.json").read_text()))


def test_openapi_snapshot():
    assert app.openapi() == json.loads((ROOT / "contracts/openapi.json").read_text())
