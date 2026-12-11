"""Render source-backed calibration results without changing frozen model/protocol files."""

import argparse
import json

from quantech.config import ROOT


def render() -> str:
    folder = ROOT / "artifacts/calibration"
    report = json.loads((folder / "report.json").read_text(encoding="utf-8"))
    protocol = json.loads((folder / "protocol.json").read_text(encoding="utf-8"))
    lines = ["# Calibration research results", "", "Generated from the frozen report and prospective protocol. All existing historical periods have already been inspected.", "",
             "## Purged development comparison", "", "Equal-fold means over six chronological outer folds. Each outer training block contains an earlier base fit and a later, disjoint calibration tail. Lower log loss and Brier are better.", "",
             "| Base model | Calibration | Log loss | Brier | Macro F1 | Classwise ECE |", "| --- | --- | ---: | ---: | ---: | ---: |"]
    for row in report["comparison"]:
        lines.append(f"| {row['model']} | {row['method']} | {row['date_weighted_log_loss']:.6f} | {row['date_weighted_brier']:.6f} | {row['macro_f1']:.6f} | {row['classwise_ece']:.6f} |")
    selected = report["selection"]
    lines += ["", f"Selection by development log loss only: **{selected['model']} / {selected['method']}**. The reused later audit did not select the method.", "",
              "## Reused later retrospective audit", "", "The same base model is compared before/after calibration, with its original training-only cutoffs. These are not the old published full-development model's scores and are not an untouched final evaluation.", "",
              "| Audit version | Log loss | Brier | Macro F1 |", "| --- | ---: | ---: | ---: |"]
    audit = report["retrospective_audit"]
    for key in ("identity", "calibrated"):
        row = audit[key]
        lines.append(f"| {key} | {row['date_weighted_log_loss']:.6f} | {row['date_weighted_brier']:.6f} | {row['macro_f1']:.6f} |")
    lines += ["", "Log loss and macro F1 worsened slightly on the reused audit; Brier changed only slightly. This does not demonstrate a reliable improvement or support production promotion.", "",
              "Paired 95% moving-date-block intervals for calibrated minus same-base identity:", ""]
    for metric, interval in audit["paired_uncertainty"]["intervals_95"].items():
        lines.append(f"- {metric}: [{interval[0]:.6f}, {interval[1]:.6f}]")
    lines += ["", "Blocks retain all portfolios of each date and do not bridge quality gaps. Both intervals include zero.", "",
              "## Frozen candidate and prospective test", "",
              f"Base features end {report['frozen_candidate']['fit']['feature_end']}; calibration features end {report['frozen_candidate']['calibration_data']['feature_end']}, with labels through {report['frozen_candidate']['calibration_data']['labels_through']}.", "",
              f"Protocol locked at {protocol['locked_at_utc']}. Test features must be strictly after {protocol['feature_dates_after']}. Required sample: the first {protocol['required_feature_sessions']} reviewed sessions, all {protocol['portfolio_count']} fixed portfolios, with {protocol['horizon_sessions']}-session forward labels.", "",
              "**Final status: pending new prospective labels. Final score: unavailable.** No interim outcome scores are released. Existing history cannot be relabeled as untouched. Synthetic portfolios share market episodes and do not multiply the independent sample size.", "",
              f"Frozen candidate SHA-256: `{protocol['model_sha256']}`.", "",
              "The original Tree SHAP/counterfactual prototype and saved strategy evidence retain their recorded models. This candidate is experimental and not production approved.", "",
              "Full fold boundaries, cutoffs, calibration parameters, class reliability bins and source fingerprints: [report.json](report.json). Future capture/evaluation workflow: [research validation guide](../../docs/CALIBRATION_AND_FINAL_EVALUATION.md).", ""]
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    output = ROOT / "artifacts/calibration/RESULTS.md"
    text = render()
    if args.check:
        if output.read_text(encoding="utf-8") != text:
            raise ValueError("Calibration summary differs from frozen research evidence")
    else:
        output.write_text(text, encoding="utf-8")
    print("Calibration summary verified" if args.check else "Calibration summary generated")


if __name__ == "__main__":
    main()
