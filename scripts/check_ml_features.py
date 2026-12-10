"""Check twenty actual portfolio/date samples against truncated-history features."""

import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from quantech.fingerprints import text_sha256
from quantech.data.research import load_research_panel
from quantech.ml.dataset import generate_portfolios
from quantech.ml.features import FeatureEngine

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    report = json.loads((ROOT / "artifacts/validation_report.json").read_text())
    for path, digest in report["input_hashes"].items():
        if text_sha256(ROOT / path) != digest:
            raise ValueError("Training inputs changed before the feature check.")
    config = yaml.safe_load((ROOT / "config/ml.yaml").read_text())
    dataset_path = ROOT / "data/ml/portfolio_dataset.parquet"
    dataset = pd.read_parquet(dataset_path)
    assets = report["assets"]
    portfolios = generate_portfolios(assets, config["portfolios"], config["seed"])
    prices = load_research_panel(assets + ["^NSEI", "^INDIAVIX"])
    returns = prices[assets].pct_change(fill_method=None)
    benchmark = prices["^NSEI"].pct_change(fill_method=None)
    columns = config["model_features"] + ["vol_1", "vol_5", "vol_22", "ewma_vol"]
    checked = []
    for _, sample in dataset.sample(n=min(20, len(dataset)), random_state=config["seed"]).iterrows():
        cutoff = sample["date"]
        engine = FeatureEngine(returns.loc[:cutoff], benchmark.loc[:cutoff], prices["^INDIAVIX"].loc[:cutoff])
        actual = engine.compute_features(portfolios[sample["portfolio_id"]], [cutoff])[columns].iloc[0]
        np.testing.assert_allclose(actual.to_numpy(dtype=float), sample[columns].to_numpy(dtype=float),
                                   rtol=1e-10, atol=1e-12)
        checked.append({"date": str(cutoff.date()), "portfolio_id": sample["portfolio_id"]})
    result = {"passed": True, "checks": checked, "input_hashes": report["input_hashes"],
              "dataset_sha256": hashlib.sha256(dataset_path.read_bytes()).hexdigest(),
              "tolerance": {"relative": 1e-10, "absolute": 1e-12}}
    (ROOT / "artifacts/feature_lookahead_report.json").write_text(json.dumps(result, indent=2))
    print("Actual-data feature lookahead checks passed", len(checked))


if __name__ == "__main__":
    main()
