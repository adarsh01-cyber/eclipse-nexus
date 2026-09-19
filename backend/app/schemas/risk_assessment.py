"""Pydantic schemas for the RiskAssessment model.

The existing ``RiskAssessment`` response schema (used by
``GET /api/v1/parcels/{id}/risk``) is preserved unchanged.

Layer 4 adds ``RiskFindingResponse``, ``DimensionResultResponse``, and
``RiskAssessmentSnapshotResponse`` for the new structured endpoints
(``POST /risk/assess`` and ``GET /risk/latest``). These mirror the
internal ``app.risk.models`` classes but use ``Response`` suffix to
distinguish API-layer schemas from engine-internal data containers.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

# ---------------------------------------------------------------------------
# Existing schema (Layer 1 — preserved unchanged)
# ---------------------------------------------------------------------------


class RiskAssessmentBase(BaseModel):
    parcel_id: int
    risk_score: int = Field(..., ge=0, le=100)
    risk_level: str | None = Field(None, max_length=20)
    explanation: str | None = None


class RiskAssessmentCreate(RiskAssessmentBase):
    pass


class RiskAssessmentInDBBase(RiskAssessmentBase):
    id: int
    assessed_at: datetime | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None

    model_config = ConfigDict(from_attributes=True)


class RiskAssessment(RiskAssessmentInDBBase):
    pass


# ---------------------------------------------------------------------------
# Layer 4 — structured risk assessment response schemas
# ---------------------------------------------------------------------------


class RiskFindingResponse(BaseModel):
    """A single rule evaluation result (API response shape)."""

    dimension: str
    rule_id: str
    severity: str
    points: int
    description: str
    evidence: dict[str, Any] = Field(default_factory=dict)
    missing_data: list[str] = Field(default_factory=list)

    model_config = ConfigDict(extra="forbid")


class DimensionResultResponse(BaseModel):
    """The result of evaluating one risk dimension (API response shape)."""

    score: int = Field(..., ge=0, le=100)
    weight: float = Field(..., ge=0, le=1)
    contribution: float = Field(..., ge=0)
    findings: list[RiskFindingResponse] = Field(default_factory=list)
    confidence: float = Field(..., ge=0, le=1)

    model_config = ConfigDict(extra="forbid")


class RiskAssessmentSnapshotResponse(BaseModel):
    """Full structured risk assessment (API response shape).

    Returned by ``POST /risk/assess`` and ``GET /risk/latest``.
    """

    parcel_id: str
    risk_assessment_id: int
    overall_score: int = Field(..., ge=0, le=100)
    risk_level: str
    confidence: float = Field(..., ge=0, le=1)
    dimensions: dict[str, DimensionResultResponse]
    assessed_at: datetime

    model_config = ConfigDict(extra="forbid")
