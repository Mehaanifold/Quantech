"""Typed, provenance-checked offline out-of-sample strategy evidence."""

import json
from datetime import date
from functools import lru_cache
from threading import RLock
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict

from quantech.api.risk import Metrics, BenchmarkMetrics
from quantech.config import ROOT
from quantech.fingerprints import text_sha256

router = APIRouter()


class BacktestConfig(BaseModel):
    version: str
    warmup_sessions: int
    minimum_test_sessions: int
    minimum_training_span: int
    rebalance_sessions: int
    embargo_sessions: int
    initial_capital_inr: float
    cost_bps: float
    max_turnover: float
    optimizer_profile: str
    counterfactual_step: float
    counterfactual_max_evaluations: int
    bootstrap_samples: int
    bootstrap_block_sessions: int
    rolling_sessions: int
    seed: int


class BacktestPoint(BaseModel):
    date: date
    growth: float
    drawdown: float
    net_return: float
    turnover: float
    cost_inr: float
    weights: list[float]
    rolling_beta: float | None
    rolling_alpha: float | None


class BacktestEvent(BaseModel):
    signal_date: date
    execution_date: date
    status: str
    turnover: float
    cost_inr: float
    before_weights: list[float]
    after_weights: list[float]
    details: dict[str, Any]


class BacktestResult(BaseModel):
    strategy: str
    label: str
    path: list[BacktestPoint]
    events: list[BacktestEvent]
    metrics: Metrics
    benchmark_metrics: BenchmarkMetrics
    total_turnover: float
    annualized_turnover: float
    total_cost_inr: float
    executed_rebalances: int
    held_or_failed_decisions: int
    intervals_95: dict[str, list[float]]


class BacktestEpisode(BaseModel):
    id: str
    valuation_date: date
    start: date
    end: date
    observations: int
    effective_blocks: float
    results: list[BacktestResult]


class BacktestCoverage(BaseModel):
    start: date
    end: date
    complete_sessions: int
    evaluation_sessions: int
    included: bool
    reason: str


class BacktestReport(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    version: str
    config: BacktestConfig
    assets: list[str]
    initial_weights: dict[str, float]
    coverage: list[BacktestCoverage]
    episodes: list[BacktestEpisode]
    missing_return_sessions: int
    as_of: date
    assumptions: list[str]
    input_hashes: dict[str, str]
    library_versions: dict[str, str]


_report_lock = RLock()


@lru_cache(maxsize=2)
def _parse_report(raw: str) -> BacktestReport:
    return BacktestReport.model_validate_json(raw)


@router.get("/backtest/report", response_model=BacktestReport)
def backtest_report() -> BacktestReport:
    path = ROOT / "artifacts/backtest/report.json"
    if not path.exists():
        raise HTTPException(503, detail={"code": "backtest_missing", "message": "Build the offline backtest report first."})
    try:
        with _report_lock:
            report = _parse_report(path.read_text(encoding="utf-8"))
        for source, digest in report.input_hashes.items():
            if not (ROOT / source).exists() or text_sha256(ROOT / source) != digest:
                raise HTTPException(409, detail={"code": "backtest_stale", "message": "Rebuild backtests for the current inputs and code."})
        return report
    except HTTPException:
        raise
    except (ValueError, OSError, json.JSONDecodeError) as exc:
        raise HTTPException(503, detail={"code": "backtest_invalid", "message": "The offline backtest artifact is incomplete or invalid."}) from exc
