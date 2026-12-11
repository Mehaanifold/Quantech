"""Freeze, capture, or evaluate the first prospective classifier test.

Default evaluate on frozen prices reports pending without exposing interim scores.
"""

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml

from quantech.config import ROOT
from quantech.fingerprints import text_sha256
from quantech.ml.dataset import generate_portfolios
from quantech.validation.prospective import (
    evaluate, json_hash, portfolios_for, predict_date, reviewed_panel, verify_protocol,
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["freeze", "capture", "evaluate"], nargs="?", default="evaluate")
    parser.add_argument("--panel", type=Path, default=ROOT / "artifacts/backtest/prices.json")
    parser.add_argument("--review", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    folder = ROOT / "artifacts/calibration"
    now = datetime.now(timezone.utc)
    if args.action == "freeze":
        model = json.loads((folder / "model.json").read_text(encoding="utf-8"))
        settings = yaml.safe_load((ROOT / "config/calibration.yaml").read_text())
        ml = yaml.safe_load((ROOT / "config/ml.yaml").read_text())
        portfolios = generate_portfolios(model["assets"], ml["portfolios"], ml["seed"])
        protocol = {"version": "prospective-final-v2", "locked_at_utc": now.isoformat(),
                    "feature_dates_after": max(now.astimezone(ZoneInfo("Asia/Kolkata")).date().isoformat(), model["as_of"]),
                    "observed_history_through": model["as_of"], "required_feature_sessions": settings["prospective_feature_sessions"],
                    "horizon_sessions": settings["label_horizon_sessions"], "portfolio_count": ml["portfolios"], "portfolio_seed": ml["seed"],
                    "portfolios_sha256": json_hash(portfolios), "model_sha256": text_sha256(folder / "model.json"),
                    "report_sha256": text_sha256(folder / "report.json"),
                    "bootstrap": {"bootstrap_samples": settings["bootstrap_samples"], "seed": settings["seed"],
                                  "bootstrap_block_feature_dates": settings["prospective_bootstrap_block_sessions"]},
                    "input_hashes": {**model["input_hashes"], **{s: text_sha256(ROOT / s) for s in (
                        "backend/quantech/validation/prospective.py", "scripts/prospective_validation.py")}},
                    "primary_metric": "date_weighted_log_loss", "secondary_metrics": ["date_weighted_brier", "macro_f1", "classwise_ece"],
                    "date_selection": "First 126 reviewed exchange feature sessions strictly after lock day, all 300 portfolios, no date/portfolio dropping.",
                    "policy": "No interim scores, no final-based tuning or approval; source corrections or model changes require a new prospective version. Capture and Git-commit predictions on feature day before labels mature.",
                    "production_approved": False}
        prior = folder / "protocol-v1.json"
        if prior.exists():
            protocol["supersedes_protocol_sha256"] = text_sha256(prior)
            protocol["revision_reason"] = "Require same-feature-day Git commits. No prospective captures existed before this revision; the frozen model and future-only sample rule are unchanged."
        with (folder / "protocol.json").open("x", encoding="utf-8") as handle:
            handle.write(json.dumps(protocol, indent=2) + "\n")
        print(json.dumps(protocol, indent=2))
        return
    if args.action == "capture":
        protocol, model = verify_protocol(folder)
        panel = reviewed_panel(args.panel, args.review, protocol)
        today = now.astimezone(ZoneInfo("Asia/Kolkata"))
        day = panel.index[-1]
        if day.date() != today.date() or day.date().isoformat() <= protocol["feature_dates_after"] or today.hour < 17:
            raise ValueError("Capture requires today's reviewed session after 17:00 Asia/Kolkata, strictly after the protocol lock day.")
        capture = {"as_of": str(day.date()), "captured_at_utc": now.isoformat(), "model_sha256": protocol["model_sha256"],
                   "protocol_sha256": text_sha256(folder / "protocol.json"), "panel_sha256": text_sha256(args.panel),
                   "review_sha256": text_sha256(args.review) if args.review else None,
                   "predictions": predict_date(panel, day, model, portfolios_for(protocol, model))}
        destination = folder / "predictions" / (str(day.date()) + ".json")
        destination.parent.mkdir(exist_ok=True)
        with destination.open("x", encoding="utf-8") as handle:
            handle.write(json.dumps(capture, indent=2, allow_nan=False) + "\n")
        print("Captured", destination, "Commit this file before outcomes mature; retain the source panel and review manifest.")
        return
    result = evaluate(folder, args.panel, args.review)
    if args.output:
        with args.output.open("x", encoding="utf-8") as handle:
            handle.write(json.dumps(result, indent=2, allow_nan=False) + "\n")
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
