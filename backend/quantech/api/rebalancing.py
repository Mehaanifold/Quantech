"""Allocation and bounded model-based rebalancing over the reviewed snapshot."""

from typing import Annotated, Any

import numpy as np
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from quantech.allocation.optimizers import Constraints, feasible, optimize, risk_tier_to_constraints
from quantech.allocation.service import BatchPredictor, context, portfolio_summary, weights_array
from quantech.api.classifier import Classification, ClassifyRequest, Tier, classify
from quantech.counterfactual.search import find_counterfactual, turnover
from quantech.ml.features import FeatureEngine
from quantech.api.governance import governance_guard
from quantech.governance.models import GovernanceSelection
from quantech.governance.service import exposure_review, policy

router = APIRouter()


class LimitsRequest(ClassifyRequest):
    max_asset: float | None = Field(default=None, gt=0, le=1)
    max_sector: float | None = Field(default=None, gt=0, le=1)
    max_volatility: float | None = Field(default=None, gt=0, le=2)
    locked_assets: list[str] = Field(default_factory=list)
    max_turnover: float = Field(default=0.30, ge=0, le=1)
    portfolio_value_inr: float = Field(default=1000000, gt=0)
    cost_bps: float = Field(default=15, ge=0, le=1000)


class RebalanceRequest(LimitsRequest):
    profile: Tier = "Medium"


class CounterfactualRequest(LimitsRequest):
    target_tier: Tier | None = None
    step: float = Field(default=0.01, ge=0.005, le=0.1)


class AllocationResult(BaseModel):
    method: str
    status: str
    weights: dict[str, float] | None
    metrics: dict[str, float] | None
    turnover: float | None
    cost_inr: float | None
    message: str


class RecommendResponse(BaseModel):
    as_of: str
    profile: Tier
    constraints: dict[str, float | None]
    covariance_estimator: str
    estimation_sessions: int
    original: dict[str, float]
    allocations: list[AllocationResult]
    assumptions: list[str]


class NetTrade(BaseModel):
    asset: str
    weight_change: float
    amount_inr: float


class ParetoPoint(BaseModel):
    turnover: float
    probability: float


class CounterfactualResponse(BaseModel):
    found: bool
    target_tier: Tier
    as_of: str
    new_weights: dict[str, float]
    original_weights: dict[str, float]
    constraints: dict[str, float | None]
    max_turnover: float
    search_step: float
    portfolio_value_inr: float
    cost_bps: float
    net_trades: list[NetTrade]
    turnover: float
    cost_inr: float
    before: Classification
    after: Classification
    before_metrics: dict[str, float]
    after_metrics: dict[str, float]
    shap_high_diff: dict[str, float]
    pareto: list[ParetoPoint]
    evaluated: int
    depth_reached: int
    timed_out: bool
    constraints_satisfied: bool
    warning: str | None
    narrative: str
    assumptions: list[str]
    failure_reason: str | None = None


class AllocationOptions(BaseModel):
    as_of: str
    assets: list[str]
    profiles: dict[str, dict[str, float | None]]
    examples: dict[str, dict[str, float]]
    sector_groups: dict[str, dict[str, float]]


@router.get("/allocation/options", response_model=AllocationOptions)
def allocation_options() -> AllocationOptions:
    import yaml
    from quantech.config import ROOT

    metadata, _, _, _, _, _ = context()
    assets = metadata["assets"]
    diversified = dict.fromkeys(assets, 1 / len(assets))
    tech = {asset: 0.0 for asset in assets}
    tech.update({"TCS.NS": 0.4, "INFY.NS": 0.4, "GOLDBEES.NS": 0.2})
    gold = {asset: 0.6 / (len(assets) - 1) for asset in assets}
    gold["GOLDBEES.NS"] = 0.4
    profiles = {}
    for tier in ("Low", "Medium", "High"):
        limit = risk_tier_to_constraints(tier)
        profiles[tier] = {"max_asset": limit.max_asset, "max_sector": limit.max_sector,
                          "max_volatility": limit.max_volatility}
    return AllocationOptions(
        as_of=metadata["as_of"], assets=assets, profiles=profiles,
        examples={"Diversified": diversified, "Tech-heavy": tech, "Gold-heavy": gold},
        sector_groups=yaml.safe_load((ROOT / "config/scenarios.yaml").read_text())["holdings"])


def _setup(request: LimitsRequest, profile: Tier = "Medium", governance: GovernanceSelection | None = None) -> tuple[dict[str, Any], Any, FeatureEngine, np.ndarray,
                                             np.ndarray, np.ndarray, tuple[int, ...], Constraints]:
    metadata, model, engine, covariance, sectors, names = context()
    if request.as_of is not None and request.as_of.isoformat() != metadata["as_of"]:
        raise HTTPException(422, detail={"code": "unsupported_date", "message": "Use snapshot " + metadata["as_of"]})
    try:
        original = weights_array(request.weights, metadata["assets"])
        if set(request.locked_assets).difference(metadata["assets"]):
            raise ValueError("Locked assets must belong to the supported universe.")
    except ValueError as exc:
        raise HTTPException(422, detail={"code": "unsupported_assets", "message": str(exc)}) from exc
    locked = tuple(metadata["assets"].index(name) for name in request.locked_assets)
    base = risk_tier_to_constraints(profile)
    limits = Constraints(request.max_asset if request.max_asset is not None else base.max_asset,
                         request.max_sector if request.max_sector is not None else base.max_sector,
                         request.max_volatility if request.max_volatility is not None else base.max_volatility)
    if governance is not None and governance.mode == "enforce":
        selected = policy()[0].profiles[governance.profile]
        limits = Constraints(min(limits.max_asset, selected.max_asset), min(limits.max_sector, selected.max_sector), limits.max_volatility)
    return metadata, model, engine, covariance, sectors, original, locked, limits


def _candidate_violations(weights: np.ndarray, assets: list[str], governance: GovernanceSelection | None) -> list[str]:
    if governance is None or governance.mode != "enforce":
        return []
    checks, _, _ = exposure_review(dict(zip(assets, map(float, weights), strict=True)), governance)
    return [f"{check.name} is outside the selected governance limit" for check in checks if check.passed is not True]


@router.post("/portfolio/recommend", response_model=RecommendResponse)
def recommend(request: RebalanceRequest, governance: Annotated[GovernanceSelection | None, Depends(governance_guard)] = None) -> RecommendResponse:
    metadata, _, engine, covariance, sectors, original, locked, limits = _setup(request, request.profile, governance)
    results = []
    for method in ("equal_weight", "hrp", "minimum_variance"):
        weights, status = optimize(covariance, sectors, limits, method, original, locked, request.max_turnover)
        if weights is None:
            results.append(AllocationResult(method=method, status=status, weights=None, metrics=None,
                                            turnover=None, cost_inr=None,
                                            message="No verified allocation satisfies these constraints."))
            continue
        violations = _candidate_violations(weights, metadata["assets"], governance)
        if violations:
            results.append(AllocationResult(method=method, status="governance_rejected", weights=None, metrics=None,
                                            turnover=None, cost_inr=None, message="; ".join(violations)))
            continue
        moved = turnover(weights, original)
        results.append(AllocationResult(
            method=method, status=status,
            weights=dict(zip(metadata["assets"], map(float, weights), strict=True)),
            metrics=portfolio_summary(weights, engine, metadata["assets"], covariance),
            turnover=moved, cost_inr=moved * request.portfolio_value_inr * (request.cost_bps / 10000),
            message="Verified feasible allocation.",
        ))
    return RecommendResponse(
        as_of=metadata["as_of"], profile=request.profile,
        constraints={"max_asset": limits.max_asset, "max_sector": limits.max_sector,
                     "max_volatility": limits.max_volatility},
        covariance_estimator="Ledoit-Wolf daily covariance", estimation_sessions=252,
        original=portfolio_summary(original, engine, metadata["assets"], covariance),
        allocations=results, assumptions=[
            "Optimizer weights use the latest complete 252-session window and carry estimation uncertainty.",
            "HRP uses single linkage and recursive bisection, followed by a labeled feasibility projection when needed.",
            "Volatility ceilings describe the covariance estimate; ML tier predictions require separate scoring.",
            "One-way turnover is half the sum of absolute weight changes. Costs use that turnover times the stated basis-point rate.",
            "Return figures are backward-looking.",
            "INR trades reference the input capital before fees; the separate cost estimate requires cash funding.",
            "Sector caps use the dated scenario groups, including Reliance's simplified whole-share oil/gas assignment.",
        ])


@router.post("/portfolio/counterfactual", response_model=CounterfactualResponse)
def counterfactual(request: CounterfactualRequest, governance: Annotated[GovernanceSelection | None, Depends(governance_guard)] = None) -> CounterfactualResponse:
    before = classify(ClassifyRequest(weights=request.weights, as_of=request.as_of))
    tiers: list[Tier] = ["Low", "Medium", "High"]
    target = tiers.index(request.target_tier) if request.target_tier else max(0, tiers.index(before.tier) - 1)
    metadata, model, engine, covariance, sectors, original, locked, limits = _setup(request, tiers[target], governance)
    predictor = BatchPredictor(metadata, model, engine)
    seed, _ = optimize(covariance, sectors, limits, "minimum_variance",
                                        original, locked, request.max_turnover)
    failure_reason = None
    if seed is None:
        failure_reason = "The specified caps, volatility ceiling, locks and turnover budget have no verified feasible allocation."
        outcome: dict[str, Any] = {"found": False, "weights": original, "pareto": [], "evaluated": 1,
                   "depth_reached": 0, "timed_out": False}
    else:
        outcome = find_counterfactual(
            original, predictor, covariance, sectors, limits, target, locked, request.max_turnover, request.step,
        )
    weights = outcome["weights"]
    mapping = dict(zip(metadata["assets"], map(float, weights), strict=True))
    # Independently run the public entry point, including SHAP and feature checks.
    after = classify(ClassifyRequest(weights=mapping, as_of=request.as_of))
    success = bool(tiers.index(after.tier) <= target
                   and sum(after.probabilities[t] for t in tiers[:target + 1]) >= 0.55
                   and feasible(weights, covariance, sectors, limits, original, locked, request.max_turnover))
    if outcome["found"] and not success:
        raise HTTPException(500, detail={"code": "rescore_failed", "message": "Independent counterfactual verification failed."})
    violations = _candidate_violations(weights, metadata["assets"], governance) if success else []
    if violations:
        raise HTTPException(409, detail={"code": "governance_output_rejected", "message": "Counterfactual rejected by governance: " + "; ".join(violations),
                                         "candidate_weights": mapping, "violations": violations},
                            headers={**(governance._audit_headers if governance else {}), "X-Quantech-Governance-Status": "blocked"})
    moved = turnover(weights, original)
    before_metrics = portfolio_summary(original, engine, metadata["assets"], covariance)
    after_metrics = portfolio_summary(weights, engine, metadata["assets"], covariance)
    warning = None
    if tiers.index(after.tier) < tiers.index(before.tier) and after_metrics["trailing_realized_volatility"] >= before_metrics["trailing_realized_volatility"]:
        warning = "The predicted tier decreased while trailing realized volatility did not decrease."
    previous_shap = {r.feature: r.contribution for r in before.high_explanation.contributions}
    diff = {r.feature: r.contribution - previous_shap[r.feature] for r in after.high_explanation.contributions}
    return CounterfactualResponse(
        found=success, target_tier=tiers[target], as_of=metadata["as_of"], new_weights=mapping,
        original_weights=dict(zip(metadata["assets"], map(float, original), strict=True)),
        constraints={"max_asset": limits.max_asset, "max_sector": limits.max_sector,
                     "max_volatility": limits.max_volatility},
        max_turnover=request.max_turnover, search_step=request.step,
        portfolio_value_inr=request.portfolio_value_inr, cost_bps=request.cost_bps,
        net_trades=[NetTrade(asset=asset, weight_change=float(change),
                            amount_inr=float(change * request.portfolio_value_inr))
                    for asset, change in zip(metadata["assets"], weights - original, strict=True) if abs(change) > 1e-9],
        turnover=moved, cost_inr=moved * request.portfolio_value_inr * (request.cost_bps / 10000),
        before=before, after=after, before_metrics=before_metrics, after_metrics=after_metrics,
        shap_high_diff=diff, pareto=[ParetoPoint(**row) for row in outcome["pareto"]],
        evaluated=outcome["evaluated"], depth_reached=outcome["depth_reached"], timed_out=outcome["timed_out"],
        constraints_satisfied=feasible(weights, covariance, sectors, limits, original, locked, request.max_turnover),
        warning=warning,
        narrative="Lowest-turnover qualifying change found in this bounded search." if success else
                  "No qualifying change found within the search budget. Showing the best state examined.",
        failure_reason=failure_reason,
        assumptions=[
            "Model-based associations; a lower predicted tier provides no causal risk guarantee.",
            "India VIX and its change remain fixed across candidate portfolios.",
            "The search uses sparse transfers, a five-state beam, a 0.55 target-or-lower probability threshold and a four-second search budget.",
            "Pareto points describe examined states and can include states outside final risk constraints.",
            "The displayed return change is backward-looking.",
            "INR trade amounts are gross of fees; costs are reported separately.",
            "Default caps and the volatility ceiling follow the target tier; explicit overrides replace those defaults.",
        ])
