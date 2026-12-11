"""Compare rebuilt research JSON with committed HEAD using declared tolerances."""

import json
import subprocess

from quantech.config import ROOT
from verify_release import compare


def main() -> None:
    for path in ("artifacts/backtest/report.json", "artifacts/phase8/regimes.json", "artifacts/phase8/summary.json", "contracts/simulation.json", "contracts/replay.json"):
        expected = json.loads(subprocess.check_output(["git", "show", "HEAD:" + path], cwd=ROOT))
        actual = json.loads((ROOT / path).read_text(encoding="utf-8"))
        if "library_versions" in expected:
            print(path, "expected versions", expected.pop("library_versions"), "actual", actual.pop("library_versions"))
        compare(actual, expected, path)
        print("Reproduced:", path)


if __name__ == "__main__":
    main()
