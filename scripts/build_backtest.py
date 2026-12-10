"""Freeze reviewed inputs once, then reproduce strategy evidence entirely offline."""

import argparse
import json
from importlib.metadata import version
from pathlib import Path

import pandas as pd
import yaml

from quantech.backtest.report import build_report
from quantech.data.research import load_research_panel
from quantech.fingerprints import text_sha256
from quantech.ml.dataset import build_dataset, generate_portfolios
from quantech.ml.features import FeatureEngine

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh-inputs", action="store_true", help="Freeze the reviewed local raw-cache panel")
    args = parser.parse_args()
    folder = ROOT / "artifacts/backtest"
    folder.mkdir(exist_ok=True)
    config = yaml.safe_load((ROOT / "config/backtest.yaml").read_text(encoding="utf-8"))
    ml = yaml.safe_load((ROOT / "config/ml.yaml").read_text(encoding="utf-8"))
    metadata = json.loads((ROOT / "artifacts/classifier/metadata.json").read_text(encoding="utf-8"))
    assets = metadata["assets"]
    panel_path = folder / "prices.json"
    provenance_path = folder / "snapshot.json"
    if args.refresh_inputs:
        prices = load_research_panel(assets + ["^NSEI", "^INDIAVIX"])
        panel_path.write_text(json.dumps({"sessions": prices.index.strftime("%Y-%m-%d").tolist(),
                                         "columns": list(prices.columns),
                                         "values": prices.astype(object).where(prices.notna(), None).values.tolist()},
                                        indent=2, allow_nan=False), encoding="utf-8")
        provenance_path.write_text(json.dumps({"input_hashes": metadata["input_hashes"],
                                               "panel_sha256": text_sha256(panel_path)}, indent=2), encoding="utf-8")
    provenance = json.loads(provenance_path.read_text(encoding="utf-8"))
    for source, digest in provenance["input_hashes"].items():
        if text_sha256(ROOT / source) != digest:
            raise ValueError("Historical snapshot provenance is stale: " + source)
    if text_sha256(panel_path) != provenance["panel_sha256"]:
        raise ValueError("Historical panel checksum failed.")
    panel = json.loads(panel_path.read_text(encoding="utf-8"))
    prices = pd.DataFrame(panel["values"], columns=panel["columns"], index=pd.to_datetime(panel["sessions"]))
    cache = ROOT / "data/ml/backtest_dataset.parquet"
    cache_hash = cache.with_suffix(".json")
    identity = {"panel": text_sha256(panel_path), "config": text_sha256(ROOT / "config/ml.yaml"),
                "features": text_sha256(ROOT / "backend/quantech/ml/features.py"),
                "dataset": text_sha256(ROOT / "backend/quantech/ml/dataset.py")}
    if cache.exists() and cache_hash.exists() and json.loads(cache_hash.read_text(encoding="utf-8")) == identity:
        data = pd.read_parquet(cache)
    else:
        engine = FeatureEngine(prices[assets].pct_change(fill_method=None),
                               prices["^NSEI"].pct_change(fill_method=None), prices["^INDIAVIX"])
        data = build_dataset(engine, generate_portfolios(assets, ml["portfolios"], ml["seed"]), ml["horizon"], ml["stride"])
        cache.parent.mkdir(exist_ok=True)
        data.to_parquet(cache, index=False)
        cache_hash.write_text(json.dumps(identity), encoding="utf-8")
    grouping = yaml.safe_load((ROOT / "config/scenarios.yaml").read_text(encoding="utf-8"))["holdings"]
    sectors = sorted({sector for asset in assets for sector in grouping[asset]})
    import numpy as np
    sector_matrix = np.array([[grouping[asset].get(sector, 0) for asset in assets] for sector in sectors])
    report = build_report(prices, assets, data, sector_matrix, config)
    sources = list(provenance["input_hashes"]) + [
        "artifacts/backtest/prices.json", "artifacts/backtest/snapshot.json", "config/backtest.yaml", "config/scenarios.yaml",
        "backend/quantech/backtest/engine.py", "backend/quantech/backtest/strategies.py", "backend/quantech/backtest/report.py",
        "backend/quantech/backtest/statistics.py", "backend/quantech/allocation/optimizers.py",
        "backend/quantech/allocation/service.py", "backend/quantech/counterfactual/search.py",
        "backend/quantech/ml/features.py", "backend/quantech/ml/dataset.py", "backend/quantech/ml/evaluation.py",
        "backend/quantech/ml/thresholds.py", "backend/quantech/risk/metrics.py", "scripts/build_backtest.py"]
    report["input_hashes"] = {s: text_sha256(ROOT / s) for s in sources}
    report["library_versions"] = {name: version(name) for name in ("numpy", "pandas", "scikit-learn", "lightgbm", "cvxpy", "clarabel")}
    from quantech.api.backtest import BacktestReport
    validated = BacktestReport.model_validate(report)
    (folder / "report.json").write_text(validated.model_dump_json(indent=2), encoding="utf-8")
    print("Built", len(report["episodes"]), "independent backtest windows", flush=True)


if __name__ == "__main__":
    main()
