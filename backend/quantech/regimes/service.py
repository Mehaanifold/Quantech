"""Rolling past-only model refits and filtered market-regime records."""

from typing import Any

import numpy as np
import pandas as pd

from quantech.regimes.hmm import fit_hmm

LABELS = ["Calm", "Normal", "Turbulent"]


def market_features(prices: pd.DataFrame) -> pd.DataFrame:
    returns = prices["^NSEI"].pct_change(fill_method=None)
    volatility = returns.rolling(20, min_periods=20).std() * np.sqrt(252)
    return pd.DataFrame({"log_return": np.log1p(returns), "log_volatility": np.log(volatility),
                         "log_vix": np.log(prices["^INDIAVIX"])}, index=prices.index).replace([np.inf, -np.inf], np.nan)


def rule_state(value: np.ndarray, config: dict[str, Any]) -> np.ndarray:
    vol, vix = np.exp(value[1]), np.exp(value[2])
    state = 2 if vix >= config["fallback_vix"][1] or vol >= config["fallback_volatility"][1] else (
        1 if vix >= config["fallback_vix"][0] or vol >= config["fallback_volatility"][0] else 0)
    return np.eye(3)[state]


def build_regimes(prices: pd.DataFrame, config: dict[str, Any]) -> dict[str, Any]:
    features = market_features(prices)
    start = max(0, len(features) - config["regime_output_sessions"])
    points, fits = [], []
    # Anchor refits to the frozen calendar origin, so appending future sessions
    # cannot shift historical fit boundaries when the output window rolls.
    first_fit = (start // config["regime_refit_sessions"]) * config["regime_refit_sessions"]
    for first in range(first_fit, len(features), config["regime_refit_sessions"]):
        history = features.iloc[max(0, first - config["regime_fit_window"]):first]
        valid = history.dropna()
        positions = features.index.get_indexer(valid.index)
        breaks = np.r_[True, np.diff(positions) != 1]
        model, previous, reason = None, None, None
        fit: dict[str, Any] = {"id": len(fits), "signal_start": str(features.index[first].date()),
                              "train_start": str(valid.index[0].date()) if len(valid) else None,
                              "train_end": str(valid.index[-1].date()) if len(valid) else None,
                              "training_observations": len(valid), "training_sequences": int(breaks.sum()),
                              "method": "rule_fallback", "reason": None, "iterations": None,
                              "log_likelihood": None, "state_volatility_centers": None}
        if len(valid) < config["regime_min_train"]:
            reason = "Insufficient past market observations for the HMM."
        else:
            try:
                candidate = fit_hmm(valid.to_numpy(), breaks, config["regime_max_iterations"], config["regime_tolerance"])
                if not candidate.converged:
                    raise ValueError("HMM did not converge within its iteration budget.")
                model = candidate
                if positions[-1] == first - 1:
                    previous = model.filter(valid.to_numpy(), breaks)[-1]
                fit.update(method="hmm_filtered", iterations=model.iterations, log_likelihood=model.log_likelihood,
                           state_volatility_centers=np.exp(model.center[1] + model.scale[1] * model.means[:, 1]).tolist())
            except (ValueError, FloatingPointError, np.linalg.LinAlgError) as exc:
                reason = str(exc)
        fit["reason"] = reason
        fits.append(fit)
        for position in range(first, min(first + config["regime_refit_sessions"], len(features))):
            value = features.iloc[position].to_numpy()
            point: dict[str, Any] = {"date": str(features.index[position].date()), "fit_id": fit["id"],
                                     "method": "unavailable", "state": None, "probabilities": None,
                                     "vix": float(np.exp(value[2])) if np.isfinite(value[2]) else None,
                                     "trailing_volatility": float(np.exp(value[1])) if np.isfinite(value[1]) else None}
            if not np.isfinite(value).all():
                previous = None
            else:
                probability = (model.filter(value[None, :], previous=previous)[0] if model is not None
                               else rule_state(value, config))
                previous = probability
                point.update(method=fit["method"], state=LABELS[int(probability.argmax())],
                             probabilities=dict(zip(LABELS, map(float, probability), strict=True)))
            if position >= start:
                points.append(point)
    return {"version": config["version"], "as_of": str(prices.index[-1].date()), "states": LABELS,
            "points": points, "fits": fits, "input_hashes": {},
            "assumptions": [
                "Market-only diagnostic from NIFTY 50 log return, trailing 20-session log volatility and log India VIX; it is independent of portfolio weights.",
                "Three-state diagonal Gaussian HMM. Standardization and parameters use only prior observations, with a maximum 756-session training span and refits every 21 sessions.",
                "Displayed probabilities are forward-filtered, never smoothed with future observations. Missing market features reset the state prior; sequence gaps are excluded from training transitions.",
                "State labels order training-only volatility centers. They are relative market states and are not calibrated crash probabilities or return forecasts.",
                "Insufficient, collapsed or nonconvergent fits use an explicitly labeled deterministic fallback: VIX 18/25 or trailing volatility 15%/25%. One-hot rule outputs are not HMM confidence.",
                "This retrospective snapshot contains revised data and historical calendar limitations. Regimes do not change allocations or the saved strategy backtests.",
            ]}
