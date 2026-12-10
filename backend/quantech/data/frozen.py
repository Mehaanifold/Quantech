"""Reviewed full historical panel shared by Phase 8 research, without raw caches."""

import json
from functools import lru_cache

import pandas as pd

from quantech.config import ROOT
from quantech.fingerprints import text_sha256


def frozen_panel() -> tuple[pd.DataFrame, str]:
    folder = ROOT / "artifacts/backtest"
    snapshot = json.loads((folder / "snapshot.json").read_text(encoding="utf-8"))
    for source, digest in snapshot["input_hashes"].items():
        if text_sha256(ROOT / source) != digest:
            raise ValueError("Historical source provenance is stale: " + source)
    digest = text_sha256(folder / "prices.json")
    if digest != snapshot["panel_sha256"]:
        raise ValueError("Historical price panel checksum failed.")
    return _load_panel(str(folder / "prices.json"), digest), digest


@lru_cache(maxsize=2)
def _load_panel(path: str, digest: str) -> pd.DataFrame:
    from pathlib import Path

    panel = json.loads(Path(path).read_text(encoding="utf-8"))
    result = pd.DataFrame(panel["values"], columns=panel["columns"], index=pd.to_datetime(panel["sessions"]), dtype=float)
    if result.index.has_duplicates or not result.index.is_monotonic_increasing:
        raise ValueError("Historical sessions must be ordered and unique.")
    return result
