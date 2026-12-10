import json
import shutil

import pytest
from fastapi.testclient import TestClient

from quantech.api import risk
from quantech.api.main import app
from quantech.config import ROOT


@pytest.mark.parametrize("route,fixture", [
    ("/risk/report", "risk.json"), ("/data/validation", "validation.json"),
])
def test_risk_routes_match_fixtures(route, fixture):
    response = TestClient(app).get(route)
    assert response.status_code == 200
    assert response.json() == json.loads((ROOT / "contracts" / fixture).read_text())


def test_missing_and_stale_reports(tmp_path, monkeypatch):
    monkeypatch.setattr(risk, "ROOT", tmp_path)
    client = TestClient(app)
    assert client.get("/risk/report").status_code == 503
    (tmp_path / "artifacts").mkdir()
    shutil.copy(ROOT / "artifacts/risk_report.json", tmp_path / "artifacts")
    response = client.get("/risk/report")
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "stale_artifact"
