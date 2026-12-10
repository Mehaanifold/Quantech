import json

import pandas as pd
import pytest

from quantech.data import cache
from quantech.risk.returns import simple_returns


def test_offline_roundtrip_and_unavailable_snapshot(tmp_path, monkeypatch):
    monkeypatch.setattr(cache, "ROOT", tmp_path)
    (tmp_path / "data").mkdir()
    expected = pd.DataFrame({"price": [100.0, 110.0]})
    expected.to_parquet(tmp_path / "prices.parquet")
    (tmp_path / "data/manifest.json").write_text(json.dumps({
        "instruments": {"A": {"status": "ok", "path": "prices.parquet"}}
    }))
    pd.testing.assert_frame_equal(cache.load_prices("A"), expected)
    with pytest.raises(ValueError):
        cache.load_prices("missing")


def test_returns_do_not_fill_missing_prices():
    prices = pd.DataFrame({"A": [100.0, None, 110.0, 121.0]})
    result = simple_returns(prices)
    assert result["A"].iloc[:3].isna().all()
    assert result["A"].iloc[3] == pytest.approx(0.1)
