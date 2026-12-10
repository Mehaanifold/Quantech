"""Local experimental inference with model availability and data-lineage checks."""

from collections.abc import Mapping

import joblib
import numpy as np
import pandas as pd

from quantech.fingerprints import text_sha256
from quantech.config import ROOT
from quantech.data.research import load_research_panel
from quantech.ml.features import FeatureEngine


def predict_portfolio(weights: Mapping[str, float], as_of: str | None = None) -> dict:
    """Require a complete causal feature window and a model already available.

    The bundle is a locally generated joblib artifact. Loading arbitrary external
    bundles is outside this interface. Missing current coverage raises explicitly.
    """
    path = ROOT / "artifacts/models/volatility.joblib"
    if not path.exists():
        raise ValueError("Run the experimental training command before local inference.")
    bundle = joblib.load(path)
    for source, digest in bundle["input_hashes"].items():
        if text_sha256(ROOT / source) != digest:
            raise ValueError("Model inputs changed; retrain before inference.")
    benchmark = "^NSEI"
    prices = load_research_panel(bundle["assets"] + [benchmark, "^INDIAVIX"])
    cutoff = pd.Timestamp(as_of) if as_of is not None else prices.index[-1]
    if cutoff <= pd.Timestamp(bundle["available_after"]):
        raise ValueError("This final model was unavailable at the requested historical date.")
    if cutoff not in prices.index:
        raise ValueError("Requested date is outside the research session calendar.")
    prices = prices.loc[:cutoff]
    engine = FeatureEngine(prices[bundle["assets"]].pct_change(fill_method=None),
                           prices[benchmark].pct_change(fill_method=None), prices["^INDIAVIX"])
    features = engine.compute_features(weights, [cutoff])[bundle["features"]]
    if features.isna().any(axis=None):
        raise ValueError("Incomplete trailing features at the requested date; no tier can be issued.")
    probabilities = np.zeros(3)
    probabilities[bundle["model"].classes_.astype(int)] = bundle["model"].predict_proba(features)[0]
    return {
        "as_of": str(cutoff.date()), "experimental": True, "production_approved": False,
        "tier": ["Low", "Medium", "High"][int(probabilities.argmax())],
        "probabilities": dict(zip(["Low", "Medium", "High"], map(float, probabilities), strict=True)),
        "annualized_volatility_cutoffs": bundle["thresholds"].tolist(),
        "features": features.iloc[0].to_dict(),
        "model_available_after": bundle["available_after"],
        "probability_calibration": "uncalibrated",
    }
