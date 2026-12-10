import hashlib
import json

import pytest

from quantech.data import turnover


def test_verified_turnover_requires_exact_window_and_source_hash(tmp_path, monkeypatch):
    monkeypatch.setattr(turnover, "ROOT", tmp_path)
    (tmp_path / "data").mkdir()
    snapshot = tmp_path / "data/manifest.json"
    snapshot.write_text("{}")
    source = tmp_path / "source.csv"
    source.write_text("official")
    reference = {
        "manifest_sha256": hashlib.sha256(snapshot.read_bytes()).hexdigest(),
        "latest_window": ["2026-12-07", "2026-12-08"],
        "comparisons": [{"ticker": "A", "date": "2026-12-07", "official_turnover_inr": 100},
                        {"ticker": "A", "date": "2026-12-08", "official_turnover_inr": 200}],
        "sources": [{"date": d, "path": "source.csv", "status": "ok",
                     "sha256": hashlib.sha256(source.read_bytes()).hexdigest()}
                    for d in ["2026-12-07", "2026-12-08"]],
    }
    (tmp_path / "data/reference_manifest.json").write_text(json.dumps(reference))
    assert turnover.load_verified_traded_values("A", "2026-12-08", 2).tolist() == [100, 200]
    with pytest.raises(ValueError, match="outside"):
        turnover.load_verified_traded_values("A", "2026-12-09", 2)
    with pytest.raises(ValueError, match="incomplete"):
        turnover.load_verified_traded_values("unknown", "2026-12-08", 2)
    source.write_text("changed")
    with pytest.raises(ValueError, match="hash mismatch"):
        turnover.load_verified_traded_values("A", "2026-12-08", 2)
