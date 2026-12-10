"""Interactive liquidity and sector scenarios over versioned offline inputs."""

from datetime import date
from math import isfinite
from pathlib import Path
from typing import Annotated, Any, Literal, cast

import yaml
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from quantech.fingerprints import text_sha256
from quantech.config import ROOT
from quantech.risk.liquidity import analyze_liquidity
from quantech.stress.sectors import SCENARIOS, sector_crash
from quantech.api.governance import governance_guard

router = APIRouter()
Nonnegative = Annotated[float, Field(ge=0)]


class Positions(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    positions_inr: dict[str, Nonnegative] = Field(min_length=1, max_length=25)

    @model_validator(mode="after")
    def validate_total(self) -> "Positions":
        total = sum(self.positions_inr.values())
        if not isfinite(total) or total <= 0:
            raise ValueError("Portfolio value must be positive and finite.")
        return self


class LiquidityRequest(Positions):
    as_of: date
    participation: float = Field(default=0.10, gt=0, le=1)
    volume_multiplier: float = Field(default=1, gt=0, le=1)
    horizon_days: int = Field(default=5, ge=1, le=252, strict=True)


class StressRequest(Positions):
    shocks: dict[str, Annotated[float, Field(ge=-1, le=0)]] = Field(min_length=1)


class TurnoverSnapshot(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    input_hashes: dict[str, str]
    sessions: list[date] = Field(min_length=20)
    histories_inr: dict[str, list[Nonnegative]]
    source: str

    @model_validator(mode="after")
    def validate_coverage(self) -> "TurnoverSnapshot":
        required = {"data/manifest.json", "data/reference_manifest.json", "config/universe.yaml"}
        if not required.issubset(self.input_hashes):
            raise ValueError("Turnover snapshot requires all source input hashes.")
        if self.sessions != sorted(set(self.sessions)):
            raise ValueError("Turnover sessions must be ordered and unique.")
        if any(len(values) != len(self.sessions) for values in self.histories_inr.values()):
            raise ValueError("Turnover histories must align with the session list.")
        return self


class Scenario(BaseModel):
    id: str
    label: str
    shocks: dict[str, float]


class ToolOptions(BaseModel):
    instruments: list[str]
    sectors: dict[str, str]
    sector_weights: dict[str, dict[str, float]]
    mapping_as_of: date
    available_sessions: list[date]
    example_positions_inr: dict[str, float]
    scenarios: list[Scenario]
    assumptions: list[str]


class LiquidityHolding(BaseModel):
    status: Literal["estimated", "zero_capacity", "unknown"]
    position_inr: float
    days_to_exit: int | None
    daily_capacity_inr: float | None = None
    sellable_inr: float | None = None
    reason: str | None = None


class LiquidityResponse(BaseModel):
    holdings: dict[str, LiquidityHolding]
    portfolio_value_inr: float
    estimated_sellable_inr: float
    known_unsold_inr: float
    unknown_inr: float
    coverage_fraction: float
    as_of: date
    window_sessions: int
    window_start: date | None
    participation: float
    volume_multiplier: float
    horizon_days: int
    snapshot_id: str
    turnover_artifact_sha256: str
    source: str
    assumptions: list[str]


class StressResponse(BaseModel):
    holding_pnl_inr: dict[str, float | None]
    sector_pnl_inr: dict[str, float]
    mapped_pnl_inr: float
    unknown_inr: float
    portfolio_return: float | None
    post_shock_value_inr: float | None
    portfolio_value_inr: float
    sector_exposure_inr: dict[str, float]
    shocks: dict[str, float]
    mapping_as_of: date
    mapping_sha256: str
    assumptions: list[str]


def _config() -> dict[str, Any]:
    return cast(dict[str, Any], yaml.safe_load((ROOT / "config/scenarios.yaml").read_text()))


def _turnover() -> dict[str, Any]:
    path = ROOT / "artifacts/turnover.json"
    if not path.exists():
        raise HTTPException(503, detail={"code": "turnover_missing", "message": "Build the verified turnover artifact first."})
    try:
        data = TurnoverSnapshot.model_validate_json(path.read_text()).model_dump(mode="json")
    except (OSError, ValidationError) as exc:
        raise HTTPException(503, detail={"code": "turnover_invalid", "message": "Rebuild the verified turnover artifact."}) from exc
    for source, digest in data["input_hashes"].items():
        if not (ROOT / source).exists() or text_sha256(ROOT / source) != digest:
            raise HTTPException(409, detail={"code": "stale_turnover", "message": "Rebuild verified turnover for the current snapshot."})
    return data


def _validate_tickers(positions: dict[str, float]) -> None:
    universe = yaml.safe_load((ROOT / "config/universe.yaml").read_text())
    unknown = sorted(set(positions).difference(universe["instruments"]))
    if unknown:
        raise HTTPException(422, detail={"code": "unknown_tickers", "message": "Unsupported holdings: " + ", ".join(unknown)})


@router.get("/portfolio/tools", response_model=ToolOptions)
def tool_options() -> ToolOptions:
    config = _config()
    universe = yaml.safe_load((ROOT / "config/universe.yaml").read_text())
    turnover = _turnover()
    labels = {
        "banking_crash": "Banking crash", "it_selloff": "IT selloff",
        "oil_and_gas_equity_crash": "Oil and gas equity crash",
        "combined_sector_crash": "Combined sector crash",
    }
    return ToolOptions(
        instruments=universe["instruments"], sectors=config["sectors"],
        sector_weights=config["holdings"], mapping_as_of=config["as_of"],
        available_sessions=turnover["sessions"], example_positions_inr=config["example_positions_inr"],
        scenarios=[Scenario(id=key, label=labels[key], shocks=value) for key, value in SCENARIOS.items()],
        assumptions=config["assumptions"],
    )


@router.post("/portfolio/liquidity", response_model=LiquidityResponse, dependencies=[Depends(governance_guard)])
def liquidity(request: LiquidityRequest) -> LiquidityResponse:
    _validate_tickers(request.positions_inr)
    data = _turnover()
    cutoff = request.as_of.isoformat()
    selected = [i for i, session in enumerate(data["sessions"]) if session <= cutoff][-20:]
    covered = len(selected) == 20 and data["sessions"][selected[-1]] == cutoff
    histories = {}
    for ticker in request.positions_inr:
        values = data["histories_inr"].get(ticker)
        if covered and values is not None and len(values) == len(data["sessions"]):
            histories[ticker] = [values[i] for i in selected]
    result = analyze_liquidity(
        request.positions_inr, histories, participation=request.participation,
        volume_multiplier=request.volume_multiplier, horizon_days=request.horizon_days,
    )
    holdings = {
        ticker: LiquidityHolding(
            **holding, position_inr=request.positions_inr[ticker],
            reason="Twenty verified sessions ending on the requested date are unavailable."
            if holding["status"] == "unknown" else None,
        )
        for ticker, holding in result["holdings"].items()
    }
    return LiquidityResponse(
        holdings=holdings, portfolio_value_inr=result["portfolio_value_inr"],
        estimated_sellable_inr=result["estimated_sellable_inr"],
        known_unsold_inr=result["known_unsold_inr"], unknown_inr=result["unknown_inr"],
        coverage_fraction=result["coverage_fraction"],
        as_of=request.as_of, window_sessions=20,
        window_start=data["sessions"][selected[0]] if covered else None,
        participation=request.participation, volume_multiplier=request.volume_multiplier,
        horizon_days=request.horizon_days, snapshot_id=data["input_hashes"]["data/manifest.json"],
        turnover_artifact_sha256=text_sha256(ROOT / "artifacts/turnover.json"),
        source=data["source"], assumptions=[
            "Holdings exit concurrently at the selected fraction of median daily INR turnover.",
            "Estimated trading capacity assumes constant conditions during liquidation.",
            "Bid-ask spreads, nonlinear market impact, circuit limits and settlement constraints require additional inputs.",
        ],
    )


@router.post("/stress/sectors", response_model=StressResponse, dependencies=[Depends(governance_guard)])
def stress(request: StressRequest) -> StressResponse:
    _validate_tickers(request.positions_inr)
    config = _config()
    unknown = sorted(set(request.shocks).difference(config["sectors"]))
    if unknown:
        raise HTTPException(422, detail={"code": "unknown_sectors", "message": "Unsupported sectors: " + ", ".join(unknown)})
    result = sector_crash(request.positions_inr, config["holdings"], request.shocks)
    exposures: dict[str, float] = {}
    for ticker, position in request.positions_inr.items():
        for sector, fraction in config["holdings"].get(ticker, {}).items():
            exposures[sector] = exposures.get(sector, 0) + position * fraction
    return StressResponse(
        **result, portfolio_value_inr=sum(request.positions_inr.values()),
        sector_exposure_inr=exposures, shocks=request.shocks, mapping_as_of=config["as_of"],
        mapping_sha256=text_sha256(ROOT / "config/scenarios.yaml"),
        assumptions=config["assumptions"],
    )


def export_tool_contracts(folder: Path) -> None:
    config = _config()
    options = tool_options()
    request = LiquidityRequest(positions_inr=config["example_positions_inr"], as_of=options.available_sessions[-1])
    scenario = StressRequest(positions_inr=config["example_positions_inr"], shocks=SCENARIOS["combined_sector_crash"])
    for name, model in (
        ("tools", options), ("liquidity_request", request), ("liquidity", liquidity(request)),
        ("stress_request", scenario), ("stress", stress(scenario)),
    ):
        (folder / f"{name}.json").write_text(model.model_dump_json(indent=2))
