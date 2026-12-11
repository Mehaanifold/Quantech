"""Locked prospective evaluation: require future sessions and pre-outcome capture."""

import json
import subprocess
from datetime import datetime, timezone, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from quantech.config import ROOT
from quantech.fingerprints import text_sha256
from quantech.ml.calibration import apply_calibration, portable_raw
from quantech.ml.calibration_research import probability_metrics, paired_probability_intervals
from quantech.ml.dataset import generate_portfolios
from quantech.ml.features import FeatureEngine
from quantech.ml.thresholds import label_volatility
from quantech.ml.evaluation import score_predictions


def json_hash(value) -> str:
    from hashlib import sha256

    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def read_panel(path: Path) -> pd.DataFrame:
    raw = json.loads(path.read_text(encoding="utf-8"))
    frame = pd.DataFrame(raw["values"], columns=raw["columns"], index=pd.to_datetime(raw["sessions"]), dtype=float)
    if frame.empty or frame.index.has_duplicates or not frame.index.is_monotonic_increasing or frame.columns.has_duplicates:
        raise ValueError("Panel requires ordered unique sessions and columns.")
    if np.isinf(frame.to_numpy()).any() or (frame <= 0).any(axis=None):
        raise ValueError("Prices must be positive and finite where supplied.")
    return frame


def verify_protocol(folder: Path):
    protocol = json.loads((folder / "protocol.json").read_text(encoding="utf-8"))
    for relative, digest in protocol["input_hashes"].items():
        path = (ROOT / relative).resolve()
        if not path.is_relative_to(ROOT.resolve()) or not path.is_file() or text_sha256(path) != digest:
            raise ValueError("Frozen protocol input changed: " + relative)
    if text_sha256(folder / "model.json") != protocol["model_sha256"] or text_sha256(folder / "report.json") != protocol["report_sha256"]:
        raise ValueError("Frozen model/report changed after protocol lock.")
    return protocol, json.loads((folder / "model.json").read_text(encoding="utf-8"))


def reviewed_panel(path: Path, review_path: Path | None, protocol):
    panel = read_panel(path)
    original = read_panel(ROOT / "artifacts/backtest/prices.json")
    if list(panel.columns) != list(original.columns) or len(panel) < len(original) or not panel.iloc[:len(original)].equals(original):
        raise ValueError("Future panels must preserve the complete frozen historical prefix exactly.")
    if review_path is None:
        if len(panel) != len(original):
            raise ValueError("New market data needs a reviewed source and exchange-calendar manifest.")
        return panel
    review = json.loads(review_path.read_text(encoding="utf-8"))
    if (review["status"] != "approved_for_research" or review["calendar_status"] != "official_sessions_verified"
            or review["panel_sha256"] != text_sha256(path)
            or not all(isinstance(review.get(key), str) and review[key].strip() for key in ("reviewed_by", "source_url", "source_snapshot_id"))
            or review["new_sessions"] != panel.index[len(original):].strftime("%Y-%m-%d").tolist()):
        raise ValueError("Source review/calendar manifest is incomplete or does not bind this panel.")
    reviewed_at = datetime.fromisoformat(review["reviewed_at_utc"])
    if reviewed_at.tzinfo is None or reviewed_at > datetime.now(timezone.utc):
        raise ValueError("Source review must have a nonfuture timezone-aware timestamp.")
    if panel.index[-1].date() > datetime.now(timezone.utc).date():
        raise ValueError("Future-dated market data is not observed evidence.")
    return panel


def prospective_dates(panel, protocol):
    return panel.index[panel.index > pd.Timestamp(protocol["feature_dates_after"])]


def portfolios_for(protocol, model):
    portfolios = generate_portfolios(model["assets"], protocol["portfolio_count"], protocol["portfolio_seed"])
    if json_hash(portfolios) != protocol["portfolios_sha256"]:
        raise ValueError("Prospective portfolios differ from the frozen design.")
    return portfolios


def predict_date(panel, as_of, model, portfolios):
    trailing = panel.loc[:as_of]
    engine = FeatureEngine(trailing[model["assets"]].pct_change(fill_method=None), trailing["^NSEI"].pct_change(fill_method=None), trailing["^INDIAVIX"])
    matrix = np.array([[weights[asset] for asset in model["assets"]] for weights in portfolios.values()])
    features = engine.compute_latest_features_batch(matrix)[model["features"]]
    if features.isna().any(axis=None):
        raise ValueError("Incomplete held-asset feature coverage; final dates cannot be skipped selectively.")
    raw = portable_raw(model["model"], features)
    calibrated = apply_calibration(raw, model["calibration"])
    identity = apply_calibration(raw, {"temperature": 1, "bias": [0, 0, 0]})
    persistence = label_volatility(features.vol_20.to_numpy(), np.asarray(model["thresholds"]))
    return {key: {"probabilities": calibrated[i].tolist(), "identity_probabilities": identity[i].tolist(),
                  "persistence_tier": int(persistence[i])}
            for i, key in enumerate(portfolios)}


def verify_capture(capture, as_of, label_end, protocol, protocol_hash, committed_at):
    stamp = datetime.fromisoformat(capture["captured_at_utc"])
    feature_day = pd.Timestamp(as_of).date()
    # Both records must exist on the feature day, before even partial future returns.
    zone = ZoneInfo("Asia/Kolkata")
    if (stamp.tzinfo is None or committed_at.tzinfo is None or stamp.astimezone(zone).date() != feature_day
            or committed_at.astimezone(zone).date() != feature_day
            or stamp.date() >= pd.Timestamp(label_end).date() or committed_at.date() >= pd.Timestamp(label_end).date()
            or committed_at < stamp - timedelta(seconds=1) or feature_day <= pd.Timestamp(protocol["feature_dates_after"]).date()
            or capture["as_of"] != str(feature_day) or capture["model_sha256"] != protocol["model_sha256"]
            or capture["protocol_sha256"] != protocol_hash):
        raise ValueError("Final predictions must be locked and committed before their outcomes mature.")


def evaluate(folder: Path, panel_path: Path, review_path: Path | None = None):
    protocol, model = verify_protocol(folder)
    panel = reviewed_panel(panel_path, review_path, protocol)
    dates = prospective_dates(panel, protocol)
    horizon = protocol["horizon_sessions"]
    mature = [date for date in dates if panel.index.get_loc(date) + horizon < len(panel)]
    required = protocol["required_feature_sessions"]
    if len(mature) < required:
        return {"status": "pending_new_prospective_labels", "score": None, "untouched": False,
                "observed_feature_sessions": len(dates), "mature_feature_sessions": len(mature),
                "required_feature_sessions": required,
                "reason": "No interim outcome scores are released before the predeclared final sample matures."}
    portfolios = portfolios_for(protocol, model)
    weights = np.array([[w[a] for a in model["assets"]] for w in portfolios.values()])
    predictions, identities, truth, groups, capture_hashes, persistence = [], [], [], [], [], []
    for day in dates[:required]:
        end = panel.index[int(panel.index.get_loc(day)) + horizon]
        path = folder / "predictions" / (str(day.date()) + ".json")
        relative = path.resolve().relative_to(ROOT.resolve()).as_posix()
        # Use committed bytes and reject any uncommitted replacement of a captured record.
        try:
            committed = subprocess.check_output(["git", "show", "HEAD:" + relative], cwd=ROOT, stderr=subprocess.DEVNULL).decode()
            commit_time = subprocess.check_output(["git", "log", "-1", "--format=%cI", "HEAD", "--", relative], cwd=ROOT).decode().strip()
        except subprocess.CalledProcessError as exc:
            raise ValueError("Missing pre-outcome committed capture: " + relative) from exc
        capture = json.loads(path.read_text(encoding="utf-8"))
        if capture != json.loads(committed):
            raise ValueError("A captured prediction has uncommitted changes.")
        verify_capture(capture, day, end, protocol, text_sha256(folder / "protocol.json"), datetime.fromisoformat(commit_time))
        recomputed = predict_date(panel, day, model, portfolios)
        if set(capture["predictions"]) != set(portfolios):
            raise ValueError("Incomplete prospective portfolio coverage.")
        for key in portfolios:
            for field in ("probabilities", "identity_probabilities"):
                if not np.allclose(capture["predictions"][key][field], recomputed[key][field], atol=1e-10, rtol=1e-10):
                    raise ValueError("Captured inference differs from frozen model/reviewed data.")
            if capture["predictions"][key]["persistence_tier"] != recomputed[key]["persistence_tier"]:
                raise ValueError("Captured persistence baseline has changed.")
        window = panel.loc[day:end, model["assets"]].pct_change(fill_method=None).iloc[1:]
        if len(window) != horizon or window.isna().any(axis=None):
            raise ValueError("Final outcome window has missing returns; evaluation cannot drop dates.")
        outcomes = np.std(window.to_numpy() @ weights.T, axis=0, ddof=1) * np.sqrt(252)
        truth.extend(label_volatility(outcomes, np.array(model["thresholds"])))
        predictions.extend([capture["predictions"][key]["probabilities"] for key in portfolios])
        identities.extend([capture["predictions"][key]["identity_probabilities"] for key in portfolios])
        persistence.extend([capture["predictions"][key]["persistence_tier"] for key in portfolios])
        groups.extend([day] * len(portfolios))
        capture_hashes.append({"as_of": str(day.date()), "sha256": text_sha256(path), "committed_at": commit_time})
    return {"status": "completed_prospective", "untouched": True, "model_sha256": protocol["model_sha256"],
            "protocol_sha256": text_sha256(folder / "protocol.json"), "panel_sha256": text_sha256(panel_path),
            "feature_start": str(dates[0].date()), "feature_end": str(dates[required - 1].date()),
            "feature_sessions": required, "rows": len(truth), "approximate_nonoverlapping_label_episodes": required / horizon,
            "score": probability_metrics(np.asarray(truth), np.asarray(predictions), groups),
            "identity": probability_metrics(np.asarray(truth), np.asarray(identities), groups), "captures": capture_hashes,
            "persistence": score_predictions(np.asarray(truth), np.asarray(persistence)),
            "paired_uncertainty": paired_probability_intervals(np.asarray(truth), np.asarray(identities), np.asarray(predictions),
                                                               groups, panel.index, protocol["bootstrap"], stride=1),
            "claim_boundary": "First predeclared future window with pre-outcome Git captures. Requires trustworthy source reviews, clocks and repository history; cannot prove absence of human peeking. Not production approval."}
