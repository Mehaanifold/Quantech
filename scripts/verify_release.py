"""Verify integrity, exercise offline APIs, compare saved results, and time cold/warm calls.

Use --base-url http://127.0.0.1:8080/api for the deployed single-origin proxy.
No market downloads, source refresh or model retraining is performed.
"""

import argparse
import json
import math
import platform
import time
from importlib.metadata import version
from pathlib import Path

import httpx
from fastapi.testclient import TestClient

from quantech.api.main import app
from quantech.config import ROOT
from quantech.release import verify_bundle


def compare(actual, expected, path="root") -> None:
    """Numerical tolerance across native BLAS/solver platforms, exact structure/text."""
    if isinstance(expected, dict):
        if not isinstance(actual, dict) or actual.keys() != expected.keys():
            raise ValueError(path + ": keys differ")
        for key in expected:
            compare(actual[key], expected[key], path + "." + key)
    elif isinstance(expected, list):
        if not isinstance(actual, list) or len(actual) != len(expected):
            raise ValueError(path + ": lengths differ")
        for index, (left, right) in enumerate(zip(actual, expected, strict=True)):
            compare(left, right, f"{path}[{index}]")
    elif isinstance(expected, (int, float)) and not isinstance(expected, bool):
        if isinstance(actual, bool) or not isinstance(actual, (int, float)) or not math.isclose(actual, expected, rel_tol=1e-6, abs_tol=1e-8):
            raise ValueError(path + f": numeric mismatch {actual} != {expected}")
    elif actual != expected:
        raise ValueError(path + ": value differs")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    bundle = verify_bundle()
    if bundle["status"] != "ready":
        raise RuntimeError(bundle)
    client = httpx.Client(base_url=args.base_url.rstrip("/") + "/", timeout=180) if args.base_url else TestClient(app)
    timings = []
    with client:
        for path in ("health", "ready", "data/validation", "risk/report", "model/status", "model/shap-global", "model/calibration", "allocation/options", "backtest/report", "research/options", "market/regimes", "governance/status"):
            started = time.perf_counter()
            response = client.get(path)
            response.raise_for_status()
            timings.append({"endpoint": path, "seconds": time.perf_counter() - started})
        cases = [("portfolio/liquidity", "liquidity"), ("stress/sectors", "stress"),
                 ("portfolio/simulate", "simulation"), ("portfolio/replay", "replay"),
                 ("portfolio/recommend", "recommend"), ("portfolio/counterfactual", "counterfactual")]
        for endpoint, fixture in cases:
            request = json.loads((ROOT / f"contracts/{fixture}_request.json").read_text(encoding="utf-8"))
            expected = json.loads((ROOT / f"contracts/{fixture}.json").read_text(encoding="utf-8"))
            for state in ("first", "warm"):
                started = time.perf_counter()
                response = client.post(endpoint, json=request)
                response.raise_for_status()
                compare(response.json(), expected, endpoint)
                timings.append({"endpoint": endpoint, "call": state, "seconds": time.perf_counter() - started})
        metadata = json.loads((ROOT / "artifacts/classifier/metadata.json").read_text(encoding="utf-8"))
        started = time.perf_counter()
        response = client.post("portfolio/classify", json={"weights": metadata["example_weights"]})
        response.raise_for_status()
        compare(response.json(), json.loads((ROOT / "contracts/classify.json").read_text(encoding="utf-8")))
        timings.append({"endpoint": "portfolio/classify", "seconds": time.perf_counter() - started})
        started = time.perf_counter()
        response = client.post("portfolio/classify-calibrated", json={"weights": metadata["example_weights"]})
        response.raise_for_status()
        compare(response.json(), json.loads((ROOT / "contracts/classify_calibrated.json").read_text(encoding="utf-8")))
        timings.append({"endpoint": "portfolio/classify-calibrated", "seconds": time.perf_counter() - started})
    evidence = {"integrity": bundle, "platform": platform.platform(), "python": platform.python_version(),
                "libraries": {name: version(name) for name in ("numpy", "pandas", "scikit-learn", "lightgbm", "cvxpy")},
                "transport": args.base_url or "in-process TestClient",
                "timings": timings, "comparison": "relative 1e-6, absolute 1e-8; exact keys, text and ordering",
                "scope": "Offline serving and deterministic example reproduction. Not full training reproduction or a load test."}
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(evidence, indent=2))


if __name__ == "__main__":
    main()
