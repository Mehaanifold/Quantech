"""Canonical weights contract shared by upcoming portfolio endpoints."""

from datetime import date
from math import isclose

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Portfolio(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    weights: dict[str, float]
    as_of: date
    snapshot_id: str = Field(min_length=1)
    value_inr: float | None = Field(default=None, gt=0)

    @model_validator(mode="after")
    def check_weights(self) -> "Portfolio":
        if not self.weights or any(not k.strip() or v < 0 for k, v in self.weights.items()):
            raise ValueError("Provide named assets with nonnegative weights.")
        if not isclose(sum(self.weights.values()), 1, abs_tol=1e-8, rel_tol=0):
            raise ValueError("Canonical weights must sum to one.")
        return self
