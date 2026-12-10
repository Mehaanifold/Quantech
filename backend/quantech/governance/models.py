"""Portable governance contracts shared by API guards and evaluations."""

from datetime import date
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, PrivateAttr, model_validator


class GovernanceSelection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mode: Literal["advisory", "enforce"] = "advisory"
    profile: Literal["standard", "conservative"] = "standard"
    require_production_model: bool = False
    portfolio_as_of: date | None = None
    snapshot_id: str | None = Field(default=None, min_length=64, max_length=64)
    _audit_headers: dict[str, str] = PrivateAttr(default_factory=dict)


class ExposureLimits(BaseModel):
    label: str
    max_asset: float = Field(gt=0, le=1)
    max_sector: float = Field(gt=0, le=1)
    max_hhi: float = Field(gt=0, le=1)


class GovernancePolicy(BaseModel):
    version: str
    default_mode: Literal["advisory", "enforce"]
    default_profile: Literal["standard", "conservative"]
    max_source_age_calendar_days: int = Field(ge=0)
    profiles: dict[str, ExposureLimits]
    optional_extensions: dict[str, bool]

    @model_validator(mode="after")
    def supported_policy(self) -> "GovernancePolicy":
        if set(self.profiles) != {"standard", "conservative"}:
            raise ValueError("Exactly the two published research profiles are supported.")
        if any(self.optional_extensions.values()):
            raise ValueError("Optional dynamic-allocation/news extensions are not implemented and must remain disabled.")
        return self


class Evidence(BaseModel):
    name: str
    path: str
    status: Literal["verified", "missing", "invalid", "stale"]
    sha256: str | None
    message: str


class Finding(BaseModel):
    code: str
    category: Literal["exposure", "coverage", "integrity", "freshness", "model_trust", "valuation"]
    severity: Literal["warning", "error"]
    message: str
    affects: list[str]
    blocks_in_enforce: bool


class ModelScore(BaseModel):
    model: str
    purged_macro_f1: float
    fold_std: float
    holdout_macro_f1: float


class ModelTrust(BaseModel):
    model_name: str | None
    version: str | None
    experimental: bool
    production_approved: bool
    calibration: str
    training_start: date | None
    training_end: date | None
    labels_through: date | None
    volatility_cutoffs: list[float]
    distinct_training_dates: int | None
    approximate_label_episodes: float | None
    comparisons: list[ModelScore]
    backtest_windows: int | None
    backtest_observations: int | None


class GovernanceStatus(BaseModel):
    checked_on: date
    timezone: str = "Asia/Kolkata"
    status: Literal["research_only"] = "research_only"
    policy: GovernancePolicy
    policy_sha256: str
    source_as_of: date | None
    source_age_calendar_days: int | None
    evidence: list[Evidence]
    findings: list[Finding]
    model_trust: ModelTrust
    data_checks: list[dict[str, Any]]
    unresolved_data_findings: list[str]
    example_positions_inr: dict[str, float]
    assumptions: list[str]


class ExposureCheck(BaseModel):
    name: str
    actual: float | None
    limit: float
    passed: bool | None


class GovernanceAssessment(BaseModel):
    checked_on: date
    as_of: date
    mode: str
    profile: str
    require_production_model: bool
    policy_version: str
    policy_sha256: str
    assessment_id: str
    portfolio_fingerprint: str
    portfolio_value_inr: float | None
    weights: dict[str, float]
    sector_weights: dict[str, float]
    unmapped_weight: float
    exposure_status: Literal["within_limits", "breached", "unknown"]
    exposure_checks: list[ExposureCheck]
    findings: list[Finding]
    operation_allowed: dict[str, bool]
    status: Literal["review_required", "blocked"]
    assumptions: list[str]
