"""Compare rebuilt research JSON with committed HEAD using declared tolerances."""

import json
import subprocess
import re

from quantech.config import ROOT
from verify_release import compare


def training_fingerprints(report):
    """Audit native refit digests separately from numerical research outcomes.

    This applies only to per-decision refits, not source hashes or deployment models.
    Native LightGBM serialization hashes can differ between Windows and Linux.
    """
    fingerprints = []
    for episode in report.get("episodes", []):
        for result in episode["results"]:
            for event in result["events"]:
                details = event["details"]
                if "model_sha256" in details:
                    digest = details.pop("model_sha256")
                    if not isinstance(digest, str) or not re.fullmatch("[0-9a-f]{64}", digest):
                        raise ValueError("Invalid historical refit fingerprint")
                    fingerprints.append({"window": episode["id"], "strategy": result["strategy"],
                                         "signal_date": event["signal_date"], "sha256": digest})
    return fingerprints


def main() -> None:
    for path in ("artifacts/backtest/report.json", "artifacts/phase8/regimes.json", "artifacts/phase8/summary.json", "contracts/simulation.json", "contracts/replay.json"):
        expected = json.loads(subprocess.check_output(["git", "show", "HEAD:" + path], cwd=ROOT))
        actual = json.loads((ROOT / path).read_text(encoding="utf-8"))
        if "library_versions" in expected:
            print(path, "expected versions", expected.pop("library_versions"), "actual", actual.pop("library_versions"))
        left = training_fingerprints(actual)
        right = training_fingerprints(expected)
        if left or right:
            # Compare record identities too; only the native serialized digest may differ.
            compare([{k: v for k, v in row.items() if k != "sha256"} for row in left],
                    [{k: v for k, v in row.items() if k != "sha256"} for row in right], path + ".refits")
            print(path, "native refit fingerprints", json.dumps({"expected": right, "actual": left}))
        compare(actual, expected, path)
        print("Reproduced:", path)


if __name__ == "__main__":
    main()
