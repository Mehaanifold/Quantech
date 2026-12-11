"""Readiness must reject missing and tampered scientific inputs."""

import json

import pytest

from quantech.fingerprints import text_sha256
from quantech.release import verify_bundle


def test_bundle_tampering_and_missing_manifest(tmp_path):
    assert verify_bundle(tmp_path)["status"] == "unavailable"
    folder = tmp_path / "artifacts/release"
    folder.mkdir(parents=True)
    source = tmp_path / "prices.json"
    source.write_text('{"price": 10}')
    manifest = folder / "manifest.json"
    manifest.write_text(json.dumps({"files": {"prices.json": text_sha256(source)}}))
    assert verify_bundle(tmp_path)["status"] == "ready"
    source.write_text('{"price": 11}')
    assert verify_bundle(tmp_path)["status"] == "unavailable"
    source.unlink()
    assert verify_bundle(tmp_path)["status"] == "unavailable"


def test_manifest_cannot_escape_bundle(tmp_path):
    folder = tmp_path / "artifacts/release"
    folder.mkdir(parents=True)
    (folder / "manifest.json").write_text(json.dumps({"files": {"../outside": "0" * 64}}))
    assert verify_bundle(tmp_path)["status"] == "unavailable"


@pytest.mark.parametrize("manifest", [[], None, {}, {"files": []}, {"files": {}}, {"files": {"x": None}}])
def test_malformed_manifest_is_unavailable(tmp_path, manifest):
    folder = tmp_path / "artifacts/release"
    folder.mkdir(parents=True)
    (folder / "manifest.json").write_text(json.dumps(manifest))
    assert verify_bundle(tmp_path)["status"] == "unavailable"
