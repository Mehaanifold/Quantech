"""Compare a fresh calibration rebuild with the frozen candidate and numerical evidence."""

import argparse
import json
from pathlib import Path

from quantech.config import ROOT
from verify_release import compare


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("actual", type=Path)
    args = parser.parse_args()
    for filename in ("model.json", "report.json"):
        expected = json.loads((ROOT / "artifacts/calibration" / filename).read_text(encoding="utf-8"))
        actual = json.loads((args.actual / filename).read_text(encoding="utf-8"))
        if filename == "report.json":
            print("Recorded library versions:", expected.pop("libraries"), "rebuilt:", actual.pop("libraries"))
            # Serialized floating-point coefficients may have different byte identities;
            # the model's full structure/coefficients are compared separately below.
            print("Model serialization digests:", expected.pop("candidate_model_sha256"), actual.pop("candidate_model_sha256"))
        compare(actual, expected, filename)
        print("Reproduced calibration:", filename)


if __name__ == "__main__":
    main()
