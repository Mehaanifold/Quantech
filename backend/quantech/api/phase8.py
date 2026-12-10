"""Typed simulation, exact historical replay and past-filtered market diagnostics."""

from datetime import date
from functools import lru_cache
from typing import Any, Literal, cast

import numpy as np
import pandas as pd
import yaml
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, model_validator

from quantech.api.risk import Metrics
from quantech.api.tools import Positions, _validate_tickers
from quantech.config import ROOT
from quantech.data.frozen import frozen_panel
from quantech.fingerprints import text_sha256
from quantech.simulation.engine import simulate
from quantech.stress.replay import replay
from quantech.api.governance import governance_guard

router = APIRouter()


def _config() -> dict[str, Any]:
    return cast(dict[str, Any], yaml.safe_load((ROOT / "config/phase8.yaml").read_text(encoding="utf-8")))


def _panel() -> tuple[pd.DataFrame, str]:
    try:
        return frozen_panel()
    except (OSError, ValueError) as exc:
        raise HTTPException(503, detail={"code": "phase8_prices_unavailable", "message": "Reviewed historical price inputs are missing, invalid or stale."}) from exc


class EventOption(BaseModel):
    id: str
    label: str
    start: date
    end: date
    endpoints_covered: bool


class Phase8Options(BaseModel):
    as_of: date
    first_price_date: date
    eligible_assets: list[str]
    example_positions_inr: dict[str, float]
    events: list[EventOption]
    default_lookback: int
    maximum_path_sessions: int
    panel_sha256: str


@router.get("/research/options", response_model=Phase8Options)
def research_options() -> Phase8Options:
    prices, digest = _panel()
    config = _config()
    assets = [c for c in prices.columns if not c.startswith("^")]
    return Phase8Options(as_of=prices.index[-1].date(), first_price_date=prices.index[0].date(),
                         eligible_assets=assets, example_positions_inr=dict.fromkeys(assets, 100000),
                         events=[EventOption(**event, endpoints_covered=pd.Timestamp(event["start"]) in prices.index
                                             and pd.Timestamp(event["end"]) in prices.index) for event in config["events"]],
                         default_lookback=config["simulation_lookback"], maximum_path_sessions=config["simulation_max_path_sessions"],
                         panel_sha256=digest)


class Phase8Portfolio(Positions):
    @model_validator(mode="after")
    def bounded_capital(self) -> "Phase8Portfolio":
        if not 1e-8 <= sum(self.positions_inr.values()) <= 1e15:
            raise ValueError("Research portfolio value must be between 0.00000001 and 1,000,000,000,000,000 INR.")
        return self


class SimulationRequest(Phase8Portfolio):
    as_of: date
    method: Literal["both", "gaussian", "block_bootstrap"] = "both"
    lookback: int = Field(default=252, ge=60, le=756, strict=True)
    horizon: int = Field(default=20, ge=1, le=252, strict=True)
    paths: int = Field(default=2000, ge=100, le=5000, strict=True)
    block: int = Field(default=5, ge=1, le=60, strict=True)
    seed: int = Field(default=42, ge=0, le=4294967295, strict=True)
    drift: Literal["zero_log", "historical_log"] = "zero_log"
    target_return: float = Field(default=0.05, ge=-1, le=2)

    @model_validator(mode="after")
    def resource_budget(self) -> "SimulationRequest":
        if self.paths * self.horizon > _config()["simulation_max_path_sessions"]:
            raise ValueError("Reduce paths or horizon to at most 250,000 simulated path-sessions per method.")
        if self.block > self.lookback:
            raise ValueError("Block size must not exceed the estimation window.")
        return self


class FanPoint(BaseModel):
    session: int
    p05: float
    median: float
    p95: float


class SimulationResult(BaseModel):
    method: str
    seed: int
    paths: int
    horizon_sessions: int
    block_sessions: int | None
    drift: str
    fit_start: date
    fit_end: date
    fit_sessions: int
    portfolio_value_inr: float
    target_return: float
    probability_loss: float
    probability_target: float
    loss_frequency_interval_95: list[float]
    target_frequency_interval_95: list[float]
    mean_terminal_return: float
    median_terminal_return: float
    terminal_return_p05: float
    terminal_return_p95: float
    terminal_var_95: float
    terminal_cvar_95: float
    terminal_var_inr: float
    terminal_cvar_inr: float
    median_max_drawdown: float
    p95_max_drawdown: float
    fan: list[FanPoint]


class SimulationResponse(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    as_of: date
    protocol_version: str
    weights: dict[str, float]
    panel_sha256: str
    results: list[SimulationResult]
    assumptions: list[str]


@router.post("/portfolio/simulate", response_model=SimulationResponse, dependencies=[Depends(governance_guard)])
def simulate_portfolio(request: SimulationRequest) -> SimulationResponse:
    _validate_tickers(request.positions_inr)
    prices, digest = _panel()
    positions = {ticker: value for ticker, value in request.positions_inr.items() if value > 0}
    unknown = set(positions).difference(prices.columns)
    if unknown:
        raise HTTPException(422, detail={"code": "simulation_coverage", "message": "The entire portfolio requires verified return coverage. Missing: " + ", ".join(sorted(unknown))})
    if pd.Timestamp(request.as_of) not in prices.index:
        raise HTTPException(422, detail={"code": "simulation_date", "message": "Choose an exact reviewed price session at or before " + str(prices.index[-1].date()) + "."})
    assets = sorted(positions)
    history = prices.loc[:str(request.as_of), assets].pct_change(fill_method=None).tail(request.lookback)
    if len(history) != request.lookback or not np.isfinite(history.to_numpy()).all():
        raise HTTPException(422, detail={"code": "simulation_history", "message": "The requested consecutive estimation window contains missing returns or insufficient history; no dates were filled or dropped."})
    capital = sum(positions.values())
    weights = np.array([positions[asset] / capital for asset in assets])
    methods = ["gaussian", "block_bootstrap"] if request.method == "both" else [request.method]
    try:
        results = [SimulationResult.model_validate(simulate(
            history, weights, method, horizon=request.horizon, paths=request.paths, block=request.block,
            seed=request.seed, drift=request.drift, target_return=request.target_return, capital=capital)) for method in methods]
    except ValueError as exc:
        raise HTTPException(422, detail={"code": "simulation_inputs", "message": str(exc)}) from exc
    return SimulationResponse(as_of=request.as_of, protocol_version=_config()["version"], weights=dict(zip(assets, map(float, weights), strict=True)),
                              panel_sha256=digest, results=results, assumptions=[
        "Conditional distribution experiments, not calibrated return forecasts. Terminal loss/target probabilities describe the selected model and inputs.",
        "Gaussian draws use Ledoit-Wolf covariance of daily log returns and independent time increments. Log-Gaussian prices remain positive, but this model can understate heavy tails and serial dependence.",
        "Historical moving blocks use common non-circular indices across holdings, preserving observed within-block dependence. Block joins and limited tail observations constrain extrapolation.",
        "Zero-log drift subtracts historical mean log returns for bootstrap and uses zero mean log increments for Gaussian draws. It does not imply zero expected arithmetic portfolio return. Historical-log drift uses the sample log-return mean without forecasting approval.",
        "Initial weights buy and hold; holdings drift during each path. No fees, taxes, slippage, distributions paid separately, rebalancing or liquidity execution model.",
        "Fan bounds are pointwise 5th/50th/95th percentiles, not individual paths or a simultaneous confidence band. VaR/CVaR are signed terminal losses at 95% confidence over the chosen horizon.",
        "Wilson intervals describe finite Monte Carlo sampling error only and exclude parameter/model/data uncertainty. Seeded paths reproduce for fixed inputs and library versions.",
    ])


class ReplayRequest(Phase8Portfolio):
    as_of: date
    event_id: str = Field(min_length=1, max_length=80)


class ReplayPoint(BaseModel):
    date: date
    value_inr: float
    benchmark_growth: float
    growth: float


class ReplayResponse(BaseModel):
    protocol_version: str
    event_id: str
    label: str
    start: date
    end: date
    as_of: date
    status: Literal["available", "unavailable"]
    reason: str | None
    observations: int
    portfolio_value_inr: float
    portfolio_return: float | None
    pnl_inr: float | None
    post_value_inr: float | None
    benchmark_return: float | None
    holding_pnl_inr: dict[str, float]
    repriced_positions_inr: dict[str, float]
    path: list[ReplayPoint]
    metrics: Metrics | None
    panel_sha256: str
    assumptions: list[str]


@router.post("/portfolio/replay", response_model=ReplayResponse, dependencies=[Depends(governance_guard)])
def replay_portfolio(request: ReplayRequest) -> ReplayResponse:
    _validate_tickers(request.positions_inr)
    event = next((e for e in _config()["events"] if e["id"] == request.event_id), None)
    if event is None:
        raise HTTPException(422, detail={"code": "unknown_replay", "message": "Select a documented historical event."})
    prices, digest = _panel()
    positions = {ticker: value for ticker, value in request.positions_inr.items() if value > 0}
    result = replay(prices, positions, event["start"], event["end"], request.as_of.isoformat())
    return ReplayResponse(protocol_version=_config()["version"], event_id=event["id"], label=event["label"], as_of=request.as_of,
                          portfolio_value_inr=sum(positions.values()), panel_sha256=digest, **result, assumptions=[
        "Historical event replay of today's supplied weight mix and capital, bought at the event's starting close and held through its ending close. This is not the investor's actual transaction history.",
        "Exact cached adjusted prices reprice every holding and allow weights to drift. No missing sessions are filled or skipped. Uncovered events return no partial portfolio P&L.",
        "NIFTY 50 is a cost-free non-investable price-index reference; adjusted holdings can include distributions. No transaction costs, slippage, liquidity or lot-size constraints.",
        "Named windows were fixed before measuring P&L. Current surviving instruments and retrospective data/calendar corrections limit historical inference. Direct sector shocks elsewhere are hypothetical inputs; this panel replays recorded price changes.",
    ])


class RegimePoint(BaseModel):
    date: date
    fit_id: int
    method: Literal["hmm_filtered", "rule_fallback", "unavailable"]
    state: str | None
    probabilities: dict[str, float] | None
    vix: float | None
    trailing_volatility: float | None


class RegimeFit(BaseModel):
    id: int
    signal_start: date
    train_start: date | None
    train_end: date | None
    training_observations: int
    training_sequences: int
    method: str
    reason: str | None
    iterations: int | None
    log_likelihood: float | None
    state_volatility_centers: list[float] | None


class RegimeReport(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    version: str
    as_of: date
    states: list[str]
    points: list[RegimePoint]
    fits: list[RegimeFit]
    input_hashes: dict[str, str]
    assumptions: list[str]
    library_versions: dict[str, str]


@lru_cache(maxsize=2)
def _parse_regimes(raw: str) -> RegimeReport:
    return RegimeReport.model_validate_json(raw)


@router.get("/market/regimes", response_model=RegimeReport)
def market_regimes(as_of: date | None = None, window_sessions: int = Query(default=126, ge=21, le=504)) -> RegimeReport:
    path = ROOT / "artifacts/phase8/regimes.json"
    if not path.exists():
        raise HTTPException(503, detail={"code": "regimes_missing", "message": "Build the offline market regime report first."})
    try:
        report = _parse_regimes(path.read_text(encoding="utf-8"))
        for source, digest in report.input_hashes.items():
            if not (ROOT / source).exists() or text_sha256(ROOT / source) != digest:
                raise HTTPException(409, detail={"code": "regimes_stale", "message": "Rebuild market regimes for the current inputs and code."})
        cutoff = as_of or report.as_of
        if cutoff > report.as_of or not any(p.date == cutoff for p in report.points):
            raise HTTPException(422, detail={"code": "regime_date", "message": "Choose a covered regime session between " + str(report.points[0].date) + " and " + str(report.as_of) + "."})
        points = [p for p in report.points if p.date <= cutoff][-window_sessions:]
        fit_ids = {p.fit_id for p in points}
        return report.model_copy(update={"as_of": cutoff, "points": points, "fits": [f for f in report.fits if f.id in fit_ids]})
    except HTTPException:
        raise
    except (ValueError, OSError) as exc:
        raise HTTPException(503, detail={"code": "regimes_invalid", "message": "The regime report is incomplete or invalid."}) from exc
