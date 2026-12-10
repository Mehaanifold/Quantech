"""Signal-date covariance and purged expanding-model strategy decisions."""

from typing import Any
from hashlib import sha256

import numpy as np
import pandas as pd

from quantech.allocation.optimizers import feasible, optimize, risk_tier_to_constraints, shrunk_covariance
from quantech.allocation.service import BatchPredictor
from quantech.backtest.engine import Decision, eligible_training
from quantech.counterfactual.search import find_counterfactual
from quantech.ml.evaluation import make_classifier
from quantech.ml.features import FeatureEngine, MODEL_FEATURES
from quantech.ml.thresholds import fit_thresholds, label_volatility


class HistoricalDecisions:
    """Never load the final deployment model. Fit only eligible historical labels."""

    def __init__(self, returns: pd.DataFrame, benchmark: pd.Series, vix: pd.Series,
                 dataset: pd.DataFrame, sectors: np.ndarray, config: dict[str, Any]) -> None:
        self.returns, self.benchmark, self.vix = returns, benchmark, vix
        self.dataset, self.sectors, self.config = dataset, sectors, config
        self.models: dict[pd.Timestamp, tuple[Any, dict[str, Any]]] = {}

    def model_at(self, signal: pd.Timestamp) -> tuple[Any, dict[str, Any]]:
        if signal not in self.models:
            train = eligible_training(self.dataset, self.returns.index, signal, self.config["embargo_sessions"])
            if (train.empty or self.returns.index.get_loc(train.date.max()) - self.returns.index.get_loc(train.date.min())
                    < self.config["minimum_training_span"]):
                raise ValueError("Insufficient purged training history.")
            thresholds = fit_thresholds(train.fwd_vol.to_numpy())
            model = make_classifier("LightGBM", self.config["seed"])
            model.fit(train[MODEL_FEATURES], label_volatility(train.fwd_vol.to_numpy(), thresholds))
            if not np.array_equal(model.classes_, [0, 1, 2]):
                raise ValueError("Historical training requires all three classes.")
            audit = {"training_rows": len(train), "training_dates": int(train.date.nunique()),
                     "training_feature_start": str(train.date.min().date()),
                     "training_feature_end": str(train.date.max().date()),
                     "label_data_through": str(train.label_end.max().date()),
                     "embargo_cutoff": str(self.returns.index[int(self.returns.index.get_loc(signal)) - self.config["embargo_sessions"]].date()),
                     "thresholds": thresholds.tolist(), "model": "purged expanding LightGBM", "seed": self.config["seed"]}
            audit["model_sha256"] = sha256(model.booster_.model_to_string().replace("\r\n", "\n").encode()).hexdigest()
            self.models[signal] = model.booster_, audit
        return self.models[signal]

    def decide(self, method: str, signal: pd.Timestamp, weights: np.ndarray) -> Decision:
        if method == "original":
            return Decision(None, "buy_and_hold")
        if method == "equal_weight":
            return Decision(np.full(len(weights), 1 / len(weights)), "equal_weight")
        history = self.returns.loc[:signal].tail(252)
        covariance = shrunk_covariance(history)
        if method != "counterfactual":
            limits = risk_tier_to_constraints(self.config["optimizer_profile"])
            target, status = optimize(covariance, self.sectors, limits, method, weights,
                                      max_turnover=self.config["max_turnover"])
            return Decision(target, status, {"covariance_end": str(signal.date()), "sessions": len(history)})
        model, audit = self.model_at(signal)
        engine = FeatureEngine(history, self.benchmark.loc[history.index], self.vix.loc[history.index])
        predictor = BatchPredictor({"features": MODEL_FEATURES}, model, engine)
        before = predictor(weights[None, :])[0]
        tier = int(before.argmax())
        target_tier = max(0, tier - 1)
        limits = risk_tier_to_constraints(["Low", "Medium", "High"][target_tier])
        seed, feasibility_status = optimize(covariance, self.sectors, limits, "minimum_variance", weights,
                                            max_turnover=self.config["max_turnover"])
        details = {**audit, "before_probabilities": before.tolist(), "target_tier": target_tier,
                   "covariance_end": str(signal.date()), "constraints": vars(limits)}
        if seed is None:
            return Decision(None, "no_feasible_allocation", {**details, "solver_status": feasibility_status})
        result = find_counterfactual(weights, predictor, covariance, self.sectors, limits, target_tier,
                                     max_turnover=self.config["max_turnover"], step=self.config["counterfactual_step"],
                                     time_budget=float("inf"), max_evaluations=self.config["counterfactual_max_evaluations"])
        candidate = result["weights"]
        # Rescore directly, bypassing the candidate prediction cache.
        features = engine.compute_latest_features_batch(candidate[None, :])[MODEL_FEATURES]
        probability = np.asarray(model.predict(features, num_threads=2))[0]
        success = (bool(result["found"]) and probability.argmax() <= target_tier
                   and probability[:target_tier + 1].sum() >= 0.55
                   and feasible(candidate, covariance, self.sectors, limits, weights,
                                max_turnover=self.config["max_turnover"]))
        if result["found"] and not success:
            raise ValueError("Historical counterfactual independent verification failed.")
        return Decision(candidate if success else None, "qualifying" if success else "search_failed", {
            **details, "after_probabilities": probability.tolist(), "evaluated": result["evaluated"],
            "evaluation_budget_reached": result.get("evaluation_budget_reached", False)})
