import hashlib
import json

import pandas as pd
import pytest

from quantech.data import cache, quality
from quantech.fingerprints import text_sha256


def test_reviewed_repair_inserts_real_session_and_checks_snapshot(tmp_path, monkeypatch):
    monkeypatch.setattr(cache, "ROOT", tmp_path)
    monkeypatch.setattr(quality, "ROOT", tmp_path)
    (tmp_path / "config").mkdir()
    (tmp_path / "data").mkdir()
    (tmp_path / "config/data_quality.yaml").write_text("excluded_return_series: {}\nquarantined_prices: {}")
    path = tmp_path / "data/prices.parquet"
    pd.DataFrame({"price": [100, 104]}, index=pd.to_datetime(["2026-01-30", "2026-02-02"])).to_parquet(path)
    manifest = tmp_path / "data/manifest.json"
    manifest.write_text(json.dumps({"instruments": {"A": {
        "status": "ok", "path": "data/prices.parquet", "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}}}))
    repair = tmp_path / "data/price_repairs.json"
    repair.write_text(json.dumps({"manifest_sha256": text_sha256(manifest),
                                  "repairs": [{"ticker": "A", "date": "2026-02-01", "price": 102}]}))
    prices = quality.load_research_prices("A")
    assert prices.tolist() == [100, 102, 104]
    assert len(cache.load_prices("A")) == 2
    manifest.write_text(manifest.read_text() + "\n")
    with pytest.raises(ValueError):
        quality.load_research_prices("A")
