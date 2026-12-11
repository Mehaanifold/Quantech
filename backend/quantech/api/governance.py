"""Governance review endpoints and opt-in per-request analytical guards."""

from datetime import date
from math import isfinite
from typing import Annotated, Literal

from fastapi import APIRouter, Header, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator
from starlette.concurrency import run_in_threadpool

from quantech.governance.models import GovernanceAssessment, GovernanceSelection, GovernanceStatus
from quantech.governance.service import assess, gather, policy

router = APIRouter()
ROUTES = {"/portfolio/current-risk": "risk", "/portfolio/classify": "classify",
          "/portfolio/classify-calibrated": "classify",
          "/portfolio/recommend": "recommend", "/portfolio/counterfactual": "counterfactual",
          "/portfolio/liquidity": "liquidity", "/stress/sectors": "stress",
          "/portfolio/simulate": "simulate", "/portfolio/replay": "replay"}


class GovernanceRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    positions_inr: dict[str, Annotated[float, Field(ge=0)]] = Field(min_length=1, max_length=25)
    as_of: date
    selection: GovernanceSelection = Field(default_factory=GovernanceSelection)
    estimation_sessions: int = Field(default=252, ge=60, le=756, strict=True)

    @model_validator(mode="after")
    def positive_capital(self) -> "GovernanceRequest":
        if not isfinite(sum(self.positions_inr.values())) or sum(self.positions_inr.values()) <= 0:
            raise ValueError("Portfolio capital must be positive and finite.")
        return self


@router.get("/governance/status", response_model=GovernanceStatus)
def governance_status() -> GovernanceStatus:
    try:
        return gather()[0]
    except (ValueError, OSError, KeyError, TypeError) as exc:
        raise HTTPException(503, detail={"code": "governance_unavailable", "message": "Governance policy or evidence could not be reviewed. Check the configured research inputs."}) from exc


@router.post("/portfolio/governance", response_model=GovernanceAssessment)
def portfolio_governance(request: GovernanceRequest) -> GovernanceAssessment:
    total = sum(request.positions_inr.values())
    try:
        return assess({a: v / total for a, v in request.positions_inr.items()}, request.as_of, request.selection,
                      total, request.estimation_sessions)
    except (ValueError, OSError, KeyError, TypeError) as exc:
        raise HTTPException(503, detail={"code": "governance_unavailable", "message": "The portfolio policy review could not complete."}) from exc


async def governance_guard(
    request: Request, response: Response,
    mode: Annotated[Literal["advisory", "enforce"] | None, Header(alias="X-Quantech-Governance-Mode")] = None,
    profile: Annotated[Literal["standard", "conservative"] | None, Header(alias="X-Quantech-Governance-Profile")] = None,
    require_production_model: Annotated[bool, Header(alias="X-Quantech-Require-Production-Model")] = False,
    portfolio_as_of: Annotated[date | None, Header(alias="X-Quantech-Portfolio-Date")] = None,
    snapshot_id: Annotated[str | None, Header(alias="X-Quantech-Portfolio-Snapshot", min_length=64, max_length=64)] = None,
) -> GovernanceSelection:
    try:
        controls, _ = await run_in_threadpool(policy)
    except (ValueError, OSError, KeyError) as exc:
        raise HTTPException(503, detail={"code": "governance_unavailable", "message": "The research governance policy is invalid or missing."}) from exc
    selection = GovernanceSelection(mode=mode or controls.default_mode, profile=profile or controls.default_profile, require_production_model=require_production_model,
                                    portfolio_as_of=portfolio_as_of, snapshot_id=snapshot_id)
    try:
        body = await request.json()
        raw = body.get("weights") if "weights" in body else body.get("positions_inr")
        if not isinstance(raw, dict) or not raw:
            return selection  # Existing request schemas report malformed input.
        values = {key: float(value) for key, value in raw.items()}
        if any(not isfinite(v) or v < 0 for v in values.values()):
            return selection
        total = sum(values.values())
        if not isfinite(total) or total <= 0 or ("weights" in body and abs(total - 1) > 1e-8):
            return selection
        source_date = body.get("as_of") or portfolio_as_of
        if source_date is None:
            status = (await run_in_threadpool(gather))[0]
            source_date = status.source_as_of or status.checked_on
        if source_date is None:
            raise ValueError("No review date is available.")
        as_of = source_date if isinstance(source_date, date) else date.fromisoformat(source_date)
        weights = {key: value / total for key, value in values.items()}
        lookback = int(body.get("lookback", 252))
    except (ValueError, TypeError, AttributeError, ValidationError):
        return selection  # Preserve the endpoint's normal validation failures.
    except (OSError, KeyError) as exc:
        raise HTTPException(503, detail={"code": "governance_unavailable", "message": "Governance evidence could not be reviewed."}) from exc
    try:
        assessment = await run_in_threadpool(assess, weights, as_of, selection, None if "weights" in body else total, lookback)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise HTTPException(503, detail={"code": "governance_unavailable", "message": "Governance evidence could not be reviewed; this calculation has no completed policy check."}) from exc
    operation = ROUTES[request.url.path]
    headers = {"X-Quantech-Policy-Version": assessment.policy_version,
               "X-Quantech-Policy-Sha256": assessment.policy_sha256,
               "X-Quantech-Assessment-Id": assessment.assessment_id,
               "X-Quantech-Governance-Status": "review_required" if assessment.operation_allowed[operation] else "blocked"}
    response.headers.update(headers)
    selection._audit_headers = headers
    if not assessment.operation_allowed[operation]:
        reasons = [f.message for f in assessment.findings if f.blocks_in_enforce and operation in f.affects]
        raise HTTPException(409, detail={"code": "governance_blocked", "message": "Governance blocked this calculation: " + " ".join(reasons),
                                         "governance": assessment.model_dump(mode="json")}, headers=headers)
    return selection
