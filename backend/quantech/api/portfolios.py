"""Reviewed, stateless portfolio entry and strict UTF-8 CSV normalization."""

import csv
import hashlib
import io
import json
from datetime import date
from decimal import Decimal
from typing import Annotated, Any, Literal

import pandas as pd
import yaml
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from quantech.api.classifier import _metadata, _runtime
from quantech.api.risk import Metrics, BenchmarkMetrics
from quantech.api.schemas import Portfolio
from quantech.api.tools import Positions
from quantech.config import ROOT
from quantech.fingerprints import text_sha256
from quantech.risk.metrics import risk_metrics, benchmark_metrics
from quantech.api.governance import governance_guard

router = APIRouter()
Mode = Literal["value", "quantity", "weight"]
Amount = Annotated[Decimal, Field(ge=Decimal("0.00000001"), le=Decimal("1000000000000000"))]
FIELDS = {"value": {"value_inr"}, "quantity": {"quantity", "price_inr"}, "weight": {"weight_percent"}}


class HoldingInput(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    ticker: str = Field(min_length=1, max_length=40)
    value_inr: Amount | None = None
    quantity: Amount | None = None
    price_inr: Amount | None = None
    weight_percent: Annotated[Decimal, Field(gt=0, le=100)] | None = None


class PortfolioEntry(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    mode: Mode
    as_of: date
    holdings: list[HoldingInput] = Field(min_length=1, max_length=25)
    portfolio_value_inr: Amount | None = None

    @model_validator(mode="after")
    def check_mode(self) -> "PortfolioEntry":
        if self.mode == "weight" and self.portfolio_value_inr is None:
            raise ValueError("Weight entry requires a portfolio value in INR.")
        if self.mode != "weight" and self.portfolio_value_inr is not None:
            raise ValueError("Portfolio value is only supplied for weight entry; other modes derive it.")
        return self


class CsvPortfolioEntry(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    csv_text: str = Field(min_length=1, max_length=65536)
    as_of: date
    portfolio_value_inr: Amount | None = None


class HoldingValue(BaseModel):
    ticker: str
    quantity: float | None
    price_inr: float | None
    value_inr: float
    weight: float


class PortfolioSnapshot(Portfolio):
    portfolio_id: str
    mode: Mode
    currency: Literal["INR"] = "INR"
    valuation_basis: Literal["user_supplied"] = "user_supplied"
    holdings: list[HoldingValue]
    positions_inr: dict[str, float]
    model_compatible: bool
    unsupported_model_assets: list[str]
    snapshot_date_compatible: bool
    warnings: list[str]


class PortfolioEntryOptions(BaseModel):
    instruments: list[str]
    default_as_of: date
    model_assets: list[str]
    max_holdings: int = 25
    max_csv_bytes: int = 65536
    csv_templates: dict[str, str]
    assumptions: list[str]


def _settings() -> tuple[list[str], list[str], str]:
    universe = yaml.safe_load((ROOT / "config/universe.yaml").read_text(encoding="utf-8"))
    metadata = json.loads((ROOT / "artifacts/classifier/metadata.json").read_text(encoding="utf-8"))
    return universe["instruments"], metadata["assets"], metadata["as_of"]


@router.get("/portfolio/entry-options", response_model=PortfolioEntryOptions)
def entry_options() -> PortfolioEntryOptions:
    instruments, model_assets, as_of = _settings()
    return PortfolioEntryOptions(
        instruments=instruments, model_assets=model_assets, default_as_of=date.fromisoformat(as_of),
        csv_templates={
            "value": "ticker,value_inr\nTCS.NS,60000\nHDFCBANK.NS,40000\n",
            "quantity": "ticker,quantity,price_inr\nTCS.NS,10,3000\nHDFCBANK.NS,20,1500\n",
            "weight": "ticker,weight_percent\nTCS.NS,60\nHDFCBANK.NS,40\n",
        }, assumptions=[
            "INR only. Long-only holdings. Quantities may be fractional research units.",
            "Quantity marks are user-supplied INR unit prices on the stated valuation date; cached adjusted prices are never used as share-valuation marks.",
            "CSV is UTF-8, comma-delimited, with one exact header schema. Numeric fields use plain decimal amounts without currency symbols or thousands separators.",
            "Repeated tickers are rejected after case/space normalization. Consolidate lots before importing.",
            "Entries are reviewed in memory; the application does not persist portfolios or execute trades.",
        ])


def _invalid(issues: list[dict[str, Any]]) -> None:
    raise HTTPException(422, detail={"code": "portfolio_invalid", "message": "Review the portfolio issues before applying it.", "issues": issues})


@router.post("/portfolio/preview", response_model=PortfolioSnapshot)
def preview_portfolio(request: PortfolioEntry) -> PortfolioSnapshot:
    instruments, model_assets, as_of = _settings()
    issues: list[dict[str, Any]] = []
    valued: list[tuple[str, HoldingInput, Decimal]] = []
    seen: dict[str, int] = {}
    for number, holding in enumerate(request.holdings, start=1):
        ticker = holding.ticker.strip().upper()
        fields = {key for key in ("value_inr", "quantity", "price_inr", "weight_percent") if getattr(holding, key) is not None}
        if fields != FIELDS[request.mode]:
            issues.append({"row": number, "field": "holdings", "message": "Use only " + ", ".join(sorted(FIELDS[request.mode])) + " for this entry mode."})
            continue
        if ticker not in instruments:
            issues.append({"row": number, "field": "ticker", "message": "Unsupported instrument: " + ticker})
        if ticker in seen:
            issues.append({"row": number, "field": "ticker", "message": f"Duplicate {ticker}; first entered in row {seen[ticker]}."})
        seen[ticker] = number
        if request.mode == "quantity":
            assert holding.quantity is not None and holding.price_inr is not None
            value = holding.quantity * holding.price_inr
        elif request.mode == "weight":
            assert holding.weight_percent is not None and request.portfolio_value_inr is not None
            value = holding.weight_percent * request.portfolio_value_inr / 100
        else:
            assert holding.value_inr is not None
            value = holding.value_inr
        if not Decimal("0.00000001") <= value <= Decimal("1000000000000000"):
            issues.append({"row": number, "field": "value_inr", "message": "Each position must be between 0.00000001 and 1,000,000,000,000,000 INR."})
        valued.append((ticker, holding, value))
    if request.mode == "weight":
        weight_total = sum((h.weight_percent or Decimal(0) for h in request.holdings), Decimal(0))
        if abs(weight_total - 100) > Decimal("0.000001"):
            issues.append({"row": None, "field": "weight_percent", "message": "Weights must total 100%."})
    total = sum((v for _, _, v in valued), Decimal(0))
    if total <= 0 or total > Decimal("1000000000000000"):
        issues.append({"row": None, "field": "value_inr", "message": "Total portfolio value must be positive and at most 1,000,000,000,000,000 INR."})
    if issues:
        _invalid(issues)
    # For rounded percentage inputs, allocate the exact requested capital.
    if request.mode == "weight":
        assert request.portfolio_value_inr is not None
        valued = [(ticker, holding, value * request.portfolio_value_inr / total) for ticker, holding, value in valued]
        total = request.portfolio_value_inr
    valued.sort(key=lambda row: row[0])
    positions = {ticker: float(value) for ticker, _, value in valued}
    weights = {ticker: float(value / total) for ticker, _, value in valued}
    snapshot_id = text_sha256(ROOT / "data/manifest.json")
    identity = {"as_of": request.as_of.isoformat(), "mode": request.mode, "snapshot_id": snapshot_id,
                "holdings": [{"ticker": ticker, "value": str(value.normalize()),
                              "quantity": str(h.quantity.normalize()) if h.quantity is not None else None,
                              "price": str(h.price_inr.normalize()) if h.price_inr is not None else None}
                             for ticker, h, value in valued]}
    portfolio_id = hashlib.sha256(json.dumps(identity, sort_keys=True).encode("utf-8")).hexdigest()
    unsupported = sorted(set(positions).difference(model_assets))
    warnings = ["Values and quantity marks are user-supplied and are not verified market valuations.",
                "Historical risk and backtests describe hypothetical portfolios; a current holding list does not supply your transaction history."]
    if unsupported:
        warnings.append("Risk, classifier and allocation coverage excludes: " + ", ".join(unsupported) + ". These tools are disabled for the whole portfolio; no holdings are dropped.")
    if request.as_of.isoformat() != as_of:
        warnings.append("The risk/classifier/allocation snapshot supports " + as_of + ". Your valuation date is retained; those tools are disabled for this date.")
    return PortfolioSnapshot(
        weights=weights, as_of=request.as_of, snapshot_id=snapshot_id, value_inr=float(total),
        portfolio_id=portfolio_id, mode=request.mode, positions_inr=positions,
        holdings=[HoldingValue(ticker=ticker, quantity=float(h.quantity) if h.quantity is not None else None,
                               price_inr=float(h.price_inr) if h.price_inr is not None else None,
                               value_inr=positions[ticker], weight=weights[ticker]) for ticker, h, _ in valued],
        model_compatible=not unsupported, unsupported_model_assets=unsupported,
        snapshot_date_compatible=request.as_of.isoformat() == as_of, warnings=warnings)


@router.post("/portfolio/import/csv", response_model=PortfolioSnapshot)
def import_csv(request: CsvPortfolioEntry) -> PortfolioSnapshot:
    if len(request.csv_text.encode("utf-8")) > 65536 or "\x00" in request.csv_text:
        _invalid([{"row": None, "field": "csv", "message": "CSV must be at most 64 KiB of UTF-8 text without NUL bytes."}])
    reader = csv.reader(io.StringIO(request.csv_text.lstrip("\ufeff"), newline=""), strict=True)
    try:
        header = [name.strip().lower() for name in next(reader)]
        modes = [mode for mode, fields in FIELDS.items() if set(header) == {"ticker", *fields} and len(header) == len(fields) + 1]
        if len(modes) != 1:
            _invalid([{"row": 1, "field": "header", "message": "Use ticker,value_inr OR ticker,quantity,price_inr OR ticker,weight_percent. Extra or duplicate columns are rejected."}])
        mode = modes[0]
        holdings: list[HoldingInput] = []
        issues: list[dict[str, Any]] = []
        line_numbers: list[int] = []
        for cells in reader:
            number = reader.line_num
            if not cells or all(not value.strip() for value in cells):
                continue
            if len(holdings) + len(issues) >= 25:
                issues.append({"row": number, "field": "csv", "message": "Use at most 25 nonempty holding rows."})
                break
            if len(cells) != len(header):
                issues.append({"row": number, "field": "csv", "message": "Column count differs from the header."})
                continue
            row = dict(zip(header, (v.strip() for v in cells), strict=True))
            try:
                holdings.append(HoldingInput.model_validate(row))
                line_numbers.append(number)
            except ValidationError as exc:
                for error in exc.errors():
                    issues.append({"row": number, "field": str(error["loc"][0]), "message": error["msg"]})
        if not holdings and not issues:
            issues.append({"row": None, "field": "csv", "message": "CSV contains no holdings."})
        if issues:
            _invalid(issues)
        try:
            entry = PortfolioEntry.model_validate({"mode": mode, "as_of": request.as_of,
                                                   "holdings": holdings, "portfolio_value_inr": request.portfolio_value_inr})
        except ValidationError as exc:
            _invalid([{"row": None, "field": "portfolio", "message": error["msg"]} for error in exc.errors()])
            raise AssertionError("unreachable")
        try:
            return preview_portfolio(entry)
        except HTTPException as exc:
            if isinstance(exc.detail, dict):
                for issue in exc.detail.get("issues", []):
                    if issue["row"] is not None:
                        issue["row"] = line_numbers[issue["row"] - 1]
            raise
    except (csv.Error, StopIteration) as exc:
        _invalid([{"row": max(1, reader.line_num), "field": "csv", "message": "Malformed or empty CSV: " + str(exc)}])
        raise AssertionError("unreachable")


class CurrentRiskRequest(Positions):
    as_of: date


class CurrentPortfolioRisk(BaseModel):
    as_of: date
    start: date
    observations: int
    weights: dict[str, float]
    portfolio_value_inr: float
    metrics: Metrics
    benchmark_metrics: BenchmarkMetrics
    panel_sha256: str
    assumptions: list[str]


@router.post("/portfolio/current-risk", response_model=CurrentPortfolioRisk, dependencies=[Depends(governance_guard)])
def current_risk(request: CurrentRiskRequest) -> CurrentPortfolioRisk:
    metadata = _metadata()
    active = {ticker: value for ticker, value in request.positions_inr.items() if value > 0}
    unknown = set(active).difference(metadata["assets"])
    if unknown or request.as_of.isoformat() != metadata["as_of"]:
        raise HTTPException(422, detail={"code": "unsupported_risk_portfolio", "message": "Risk requires the complete eligible equity/gold universe subset at snapshot " + metadata["as_of"] + ". Unsupported holdings: " + ", ".join(sorted(unknown))})
    _, engine = _runtime(str(ROOT / "artifacts/classifier"), metadata["model_sha256"], metadata["panel_sha256"],
                          tuple(metadata["assets"]), tuple(metadata["features"]))
    total = sum(active.values())
    weights = {ticker: active.get(ticker, 0) / total for ticker in metadata["assets"]}
    returns = engine.portfolio_returns(weights).tail(252)
    benchmark = engine.benchmark.loc[returns.index]
    if returns.isna().any() or benchmark.isna().any() or len(returns) != 252:
        raise HTTPException(422, detail={"code": "incomplete_risk_history", "message": "A complete 252-session risk window is unavailable."})
    return CurrentPortfolioRisk(
        as_of=request.as_of, start=pd.Timestamp(returns.index[0]).date(), observations=len(returns),
        weights=weights, portfolio_value_inr=total, metrics=Metrics.model_validate(risk_metrics(returns)),
        benchmark_metrics=BenchmarkMetrics.model_validate(benchmark_metrics(returns, benchmark)),
        panel_sha256=metadata["panel_sha256"], assumptions=[
            "Hypothetical trailing daily-rebalanced portfolio using current weights, without fees or transaction history.",
            "Annualization uses 252 sessions, zero INR risk-free return and 95% historical tail confidence.",
            "Adjusted holding returns can include distributions; NIFTY 50 is a price-index benchmark.",
        ])
