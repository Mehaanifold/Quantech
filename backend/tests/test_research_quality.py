import hashlib
import json

import pandas as pd
import pytest

from quantech.data import cache, quality


def test_quarantine_preserves_gaps_and_raw_data(tmp_path, monkeypatch):
    monkeypatch.setattr(quality, "ROOT", tmp_path)
    monkeypatch.setattr(cache, "ROOT", tmp_path)
    (tmp_path / "config").mkdir()
    (tmp_path / "data").mkdir()
    (tmp_path / "config/data_quality.yaml").write_text(
        "excluded_return_series: {LIQUID: distribution_review}\n"
        "quarantined_prices: {GOLD: ['2019-12-19', '2019-12-20']}\n"
    )
    dates = pd.to_datetime(["2019-12-18", "2019-12-19", "2019-12-20", "2019-12-23"])
    original = pd.DataFrame({"price": [33.59, 0.3355, 0.3365, 33.65]}, index=dates)
    path = tmp_path / "data/gold.parquet"
    original.to_parquet(path)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    (tmp_path / "data/manifest.json").write_text(json.dumps({
        "instruments": {"GOLD": {"status": "ok", "path": "data/gold.parquet", "sha256": digest}}
    }))
    reviewed = quality.load_research_prices("GOLD")
    assert reviewed.iloc[1:3].isna().all()
    assert reviewed.pct_change(fill_method=None).isna().all()
    pd.testing.assert_frame_equal(cache.load_prices("GOLD"), original)
    with pytest.raises(ValueError, match="excluded"):
        quality.load_research_prices("LIQUID")
    original.assign(price=1).to_parquet(path)
    with pytest.raises(ValueError, match="hash mismatch"):
        quality.load_research_prices("GOLD")
