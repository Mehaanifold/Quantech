"""Verify official raw files once and export a small deployable turnover snapshot."""

import json
from pathlib import Path

import yaml

from quantech.fingerprints import text_sha256
from quantech.data.turnover import load_verified_traded_values

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    reference_path = ROOT / "data/reference_manifest.json"
    reference = json.loads(reference_path.read_text())
    universe = yaml.safe_load((ROOT / "config/universe.yaml").read_text())
    dates = reference["latest_window"]
    histories = {}
    for ticker in universe["instruments"]:
        # Refuse to publish partially verified data as a complete artifact.
        values = load_verified_traded_values(ticker, dates[-1], len(dates))
        histories[ticker] = values.tolist()
    artifact = {
        "input_hashes": {
            path: text_sha256(ROOT / path)
            for path in ("data/manifest.json", "data/reference_manifest.json", "config/universe.yaml")
        },
        "sessions": dates,
        "histories_inr": histories,
        "source": "NSE EQ bhavcopy official INR traded value",
        "source_files": [r for r in reference["sources"] if r["date"] in dates and r["status"] == "ok"],
    }
    path = ROOT / "artifacts/turnover.json"
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(artifact, indent=2, allow_nan=False))
    temporary.replace(path)


if __name__ == "__main__":
    main()
