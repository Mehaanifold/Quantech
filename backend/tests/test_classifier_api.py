import json
import shutil
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from quantech.api import classifier
from quantech.api.main import app
from quantech.config import ROOT
from quantech.explain.shap_values import normalize_shap
from quantech.ml.features import FeatureEngine
from quantech.fingerprints import text_sha256

client = TestClient(app)


def test_latest_classifier_and_all_class_additivity():
    status = client.get("/model/status")
    assert status.status_code == 200
    metadata = status.json()
    response = client.post("/portfolio/classify", json={"weights": metadata["example_weights"]})
    assert response.status_code == 200
    result = response.json()
    fixture = json.loads((ROOT / "contracts/classify.json").read_text())
    assert result["as_of"] == metadata["as_of"] == "2026-12-09"
    assert result["tier"] == fixture["tier"]
    assert sum(result["probabilities"].values()) == pytest.approx(1)
    assert list(result["probabilities"].values()) == pytest.approx(list(fixture["probabilities"].values()), abs=1e-10)
    for name in ("predicted_explanation", "high_explanation"):
        explanation = result[name]
        assert explanation["units"] == "raw_margin"
        assert explanation["base_value"] + sum(r["contribution"] for r in explanation["contributions"]) == pytest.approx(
            explanation["raw_score"], abs=1e-3)
        assert explanation["additivity_error"] < 1e-3
    assert result["experimental"] and not result["production_approved"]
    assert client.get("/model/shap-global").json()["sample_rows"] == 500


def test_shap_list_and_array_versions():
    expected = np.arange(24, dtype=float).reshape(2, 4, 3)
    legacy = [expected[:, :, i] for i in range(3)]
    np.testing.assert_array_equal(normalize_shap(expected, 2, 4), expected)
    np.testing.assert_array_equal(normalize_shap(legacy, 2, 4), expected)
    with pytest.raises(ValueError):
        normalize_shap(np.ones((3, 4)), 2, 4)


@pytest.mark.parametrize("body", [
    {"weights": {"TCS.NS": 0.5}},
    {"weights": {"LIQUIDBEES.NS": 1}},
    {"weights": {"UNKNOWN": 1}},
    {"weights": {"TCS.NS": -1, "INFY.NS": 2}},
    {"weights": {"TCS.NS": 1}, "as_of": "2025-01-01"},
])
def test_classifier_rejects_unsupported_requests(body):
    assert client.post("/portfolio/classify", json=body).status_code == 422


def test_latest_features_match_full_repaired_history():
    from quantech.data.research import load_research_panel

    # Source cache is optional in a fresh checkout. The exported complete window
    # is independently exercised by API tests in every environment.
    if not (ROOT / "data/cache").exists():
        pytest.skip("Local raw cache needed for full-history export equivalence")
    metadata = classifier._metadata()
    prices = load_research_panel(metadata["assets"] + ["^NSEI", "^INDIAVIX"])
    engine = FeatureEngine(prices[metadata["assets"]].pct_change(fill_method=None),
                           prices["^NSEI"].pct_change(fill_method=None), prices["^INDIAVIX"])
    features = engine.compute_features(metadata["example_weights"], [pd.Timestamp(metadata["as_of"])])
    actual = client.post("/portfolio/classify", json={"weights": metadata["example_weights"]}).json()
    for name in metadata["features"]:
        assert actual["features"][name] == pytest.approx(features.iloc[0][name], abs=1e-10)


def test_missing_stale_and_incomplete_classifier(tmp_path, monkeypatch):
    monkeypatch.setattr(classifier, "ROOT", tmp_path)
    classifier._cached_runtime.cache_clear()
    assert client.get("/model/status").status_code == 503
    shutil.copytree(ROOT / "artifacts/classifier", tmp_path / "artifacts/classifier")
    assert client.get("/model/status").status_code == 409
    metadata_path = tmp_path / "artifacts/classifier/metadata.json"
    metadata = json.loads(metadata_path.read_text())
    for source in metadata["input_hashes"]:
        destination = tmp_path / source
        destination.parent.mkdir(exist_ok=True, parents=True)
        shutil.copy(ROOT / source, destination)
    assert client.get("/model/status").status_code == 200
    panel_path = tmp_path / "artifacts/classifier/prices.json"
    panel = json.loads(panel_path.read_text())
    panel["values"][-1][panel["columns"].index("TCS.NS")] = None
    panel_path.write_text(json.dumps(panel))
    metadata["panel_sha256"] = text_sha256(panel_path)
    metadata_path.write_text(json.dumps(metadata))
    response = client.post("/portfolio/classify", json={"weights": {"TCS.NS": 1}})
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "incomplete_features"
    metadata_path.write_text("{}")
    assert client.get("/model/status").status_code == 503


def test_concurrent_cold_requests_share_one_model_initialization():
    metadata = classifier._metadata()
    classifier._cached_runtime.cache_clear()
    arguments = (str(ROOT / "artifacts/classifier"), metadata["model_sha256"], metadata["panel_sha256"],
                 tuple(metadata["assets"]), tuple(metadata["features"]))
    with ThreadPoolExecutor(max_workers=4) as pool:
        runtimes = list(pool.map(lambda _: classifier._runtime(*arguments), range(4)))
    assert len({id(model) for model, _ in runtimes}) == 1
    assert len({id(engine) for _, engine in runtimes}) == 1
    assert classifier._cached_runtime.cache_info().misses == 1
