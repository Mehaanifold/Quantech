"""Rebuild the initial experimental classifier and validation evidence offline."""

import json
from importlib.metadata import version
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import yaml

from quantech.fingerprints import text_sha256
from quantech.data.research import load_research_panel
from quantech.ml.dataset import build_dataset, generate_portfolios
from quantech.ml.evaluation import MODEL_NAMES, evaluate_model, make_classifier
from quantech.ml.features import FeatureEngine
from quantech.ml.thresholds import fit_thresholds, label_volatility
from quantech.validation.splitters import PurgedWalkForward, development_holdout, naive_shuffled_kfold
from quantech.validation.controls import run_controls

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    config = yaml.safe_load((ROOT / "config/ml.yaml").read_text())
    universe = yaml.safe_load((ROOT / "config/universe.yaml").read_text())
    policy = yaml.safe_load((ROOT / "config/data_quality.yaml").read_text())
    assets = [a for a in universe["instruments"] if a not in policy["excluded_return_series"]]
    prices = load_research_panel(assets + [universe["benchmark"], "^INDIAVIX"])
    returns = prices[assets].pct_change(fill_method=None)
    engine = FeatureEngine(returns, prices[universe["benchmark"]].pct_change(fill_method=None), prices["^INDIAVIX"])
    portfolios = generate_portfolios(assets, config["portfolios"], config["seed"])
    data = build_dataset(engine, portfolios, config["horizon"], config["stride"])
    dates = pd.DatetimeIndex(sorted(data.date.unique()))
    calendar = prices.index
    development_indices, holdout_indices = development_holdout(
        data, calendar, config["holdout_fraction"], config["embargo"])
    development = data.iloc[development_indices].reset_index(drop=True)
    holdout = data.iloc[holdout_indices].reset_index(drop=True)
    holdout_start = holdout.date.min()
    splitter = PurgedWalkForward(config["n_splits"], config["min_train_days"], config["horizon"], config["embargo"])
    folds = list(splitter.split(development, calendar))
    results = []
    for fold, (train_indices, test_indices) in enumerate(folds):
        train, test = development.iloc[train_indices], development.iloc[test_indices]
        for name in MODEL_NAMES:
            scores, _, _ = evaluate_model(name, train, test, config["model_features"])
            results.append({
                "model": name, "fold": fold, "train_rows": len(train), "test_rows": len(test),
                "train_dates": train.date.nunique(), "test_dates": test.date.nunique(),
                "train_end": str(train.date.max().date()), "test_start": str(test.date.min().date()),
                "test_end": str(test.date.max().date()), **scores,
            })
        print("Purged fold", fold + 1, "complete", flush=True)
    naive = []
    for fold, (tr, te) in enumerate(naive_shuffled_kfold(development, config["n_splits"], config["seed"])):
        score, _, _ = evaluate_model("LightGBM", development.iloc[tr], development.iloc[te], config["model_features"])
        naive.append({"fold": fold, **score})
    holdout_results = {}
    for name in MODEL_NAMES:
        score, _, _ = evaluate_model(name, development, holdout, config["model_features"])
        holdout_results[name] = score
    sensitivity = []
    held_portfolios = set(list(portfolios)[::5])
    ablation_features = {
        "without_vix": [f for f in config["model_features"] if f not in ("vix", "vix_change_20")],
        "without_trailing_vol": [f for f in config["model_features"] if f not in ("vol_20", "vol_60")],
        "actionable_only": [f for f in config["model_features"] if f not in ("vix", "vix_change_20")],
    }
    for fold, (tr, te) in enumerate(folds):
        train, test = development.iloc[tr], development.iloc[te]
        group_score, _, _ = evaluate_model(
            "LightGBM", train.loc[~train.portfolio_id.isin(held_portfolios)],
            test.loc[test.portfolio_id.isin(held_portfolios)], config["model_features"])
        absolute_score, _, _ = evaluate_model(
            "LightGBM", train, test, config["model_features"], absolute_thresholds=True)
        ablations = {name: evaluate_model("LightGBM", train, test, columns)[0]
                     for name, columns in ablation_features.items()}
        sensitivity.append({"fold": fold, "unseen_portfolios": group_score,
                            "absolute_thresholds": absolute_score, "ablations": ablations})
        print("Sensitivity fold", fold + 1, "complete", flush=True)
    # Train a fixed experimental LightGBM after freezing evaluation results.
    thresholds = fit_thresholds(data.fwd_vol.to_numpy())
    final_model = make_classifier("LightGBM", config["seed"])
    final_model.fit(data[config["model_features"]], label_volatility(data.fwd_vol.to_numpy(), thresholds))
    hashes = {
        name: text_sha256(ROOT / name)
        for name in ("data/manifest.json", "data/reference_manifest.json", "data/price_repairs.json", "config/universe.yaml",
                     "config/data_quality.yaml", "config/calendar_2026.yaml", "config/ml.yaml")
    }
    summary = []
    for name in MODEL_NAMES:
        values = [r["macro_f1"] for r in results if r["model"] == name]
        summary.append({"model": name, "macro_f1_mean": float(np.mean(values)),
                        "macro_f1_std": float(np.std(values, ddof=1))})
    model_folder = ROOT / "artifacts/models"
    model_folder.mkdir(exist_ok=True)
    joblib.dump({"model": final_model, "thresholds": thresholds, "features": config["model_features"],
                 "assets": assets, "input_hashes": hashes, "experimental": True,
                 "available_after": str(data.label_end.max().date()),
                 "trained_through": str(data.date.max().date())}, model_folder / "volatility.joblib")
    cache = ROOT / "data/ml"
    cache.mkdir(exist_ok=True)
    data.to_parquet(cache / "portfolio_dataset.parquet", index=False)
    report = {
        "status": "experimental; full return universe awaits data-source approval",
        "production_approved": False, "input_hashes": hashes, "config": config, "assets": assets,
        "rows": len(data), "portfolios": len(portfolios), "distinct_dates": len(dates),
        "first_date": str(dates[0].date()), "last_date": str(dates[-1].date()),
        "approximate_nonoverlapping_label_episodes": len(dates) * config["stride"] / config["horizon"],
        "holdout_start": str(holdout_start.date()), "holdout_rows": len(holdout),
        "development_rows": len(development), "folds": results, "comparison": summary,
        "naive_lightgbm": naive, "holdout": holdout_results,
        "sensitivity": sensitivity, "controls": run_controls(config["seed"]),
        "library_versions": {name: version(name) for name in ("numpy", "pandas", "scikit-learn", "lightgbm")},
        "model_available_after": str(data.label_end.max().date()),
        "final_model_thresholds": thresholds.tolist(),
        "caveats": [
            "Eleven eligible equity/gold holdings; debt sleeve excluded pending verified distributions.",
            "Historical session discrepancies and retrospective corrections remain disclosed.",
            "Synthetic portfolios share market dates and are highly dependent.",
            "Volatility tiers are annualized forward-20-session realized-volatility terciles fitted within training folds.",
            "Classical point forecasts have no probability mapping yet; probability metrics are null.",
            "Classifier probabilities are uncalibrated.",
            "Fold windows have equal eligible-date counts and can span different calendar durations.",
            "Actionable-only and without-VIX ablations coincide because VIX comprises all market-state features.",
            "Final experimental bundle uses all realized labels after held-out evaluation; it has no production-selection approval.",
        ],
    }
    (ROOT / "artifacts/validation_report.json").write_text(json.dumps(report, indent=2, allow_nan=False))
    pd.DataFrame(summary).to_csv(ROOT / "artifacts/model_comparison.csv", index=False)
    pd.DataFrame(summary).to_json(ROOT / "artifacts/model_comparison.json", orient="records", indent=2, double_precision=15)
    from quantech.ml.inference import predict_portfolio

    complete = engine.compute_features(portfolios["p000"])[config["model_features"]].dropna()
    available = complete.loc[complete.index > data.label_end.max()]
    example = {"available": False, "reason": "No complete feature window after final label maturity."}
    if not available.empty:
        example = {
            **predict_portfolio(portfolios["p000"], str(available.index[-1].date())),
            "purpose": "Retrospective experimental inference demonstration; excluded from evaluation scores.",
        }
    (ROOT / "artifacts/classifier_example.json").write_text(json.dumps(example, indent=2, allow_nan=False))
    print(json.dumps(summary, indent=2), flush=True)


if __name__ == "__main__":
    main()
