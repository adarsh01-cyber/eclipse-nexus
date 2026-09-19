"""Pydantic models for the risk engine's structured output.

These are pure data containers — no database interaction. The engine
produces a ``RiskAssessmentSnapshot`` which the API layer (Layer 4
Step 3+) will persist into the existing ``risk_assessments`` table
by serialising it to JSON in the ``explanation`` Text column.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class RiskFinding(BaseModel):
    """A single rule evaluation result.

    ``evidence`` contains factual values that triggered the rule.
    CRITICAL: evidence must NEVER contain government ID values
    (Aadhaar, PAN). Use boolean flags like ``aadhaar_present`` instead.
    """

    dimension: str = Field(..., description="Dimension key (e.g. 'ownership')")
    rule_id: str = Field(..., description="Rule identifier (e.g. 'OWN-001')")
    severity: str = Field(..., description="info / low / medium / high / critical")
    points: int = Field(..., description="Point contribution (can be negative)")
    description: str = Field(..., description="Human-readable explanation")
    evidence: dict[str, Any] = Field(
        default_factory=dict,
        description="Structured factual data that triggered the rule",
    )
    missing_data: list[str] = Field(
        default_factory=list,
        description="Names of input fields that were null/unavailable",
    )

    model_config = ConfigDict(extra="forbid")


class DimensionResult(BaseModel):
    """The result of evaluating one risk dimension."""

    score: int = Field(..., ge=0, le=100, description="Clamped dimension score 0-100")
    weight: float = Field(..., ge=0, le=1, description="Dimension weight (0-1)")
    contribution: float = Field(
        ..., ge=0, description="Weighted contribution to the overall score"
    )
    findings: list[RiskFinding] = Field(
        default_factory=list, description="All findings from this dimension"
    )
    confidence: float = Field(
        ..., ge=0, le=1, description="Data completeness for this dimension"
    )

    model_config = ConfigDict(extra="forbid")


class RiskAssessmentSnapshot(BaseModel):
    """The full risk assessment result for a parcel.

    This is the engine's output. The API layer will serialize it to JSON
    and store it in ``risk_assessments.explanation``.

    Layer 5 / Step 7 — optional ``evidence_provenance`` field carries
    safe provenance for evidence-derived facts. Contains NO raw OCR,
    NO Aadhaar/PAN, NO field values — only safe metadata (evidence_id,
    version, quality_status, document_type, etc.).
    """

    overall_score: int = Field(..., ge=0, le=100)
    risk_level: str = Field(..., description="low / medium / high / critical")
    confidence: float = Field(..., ge=0, le=1)
    dimensions: dict[str, DimensionResult] = Field(
        ..., description="Per-dimension results keyed by dimension name"
    )
    assessed_at: datetime = Field(
        ..., description="Server timestamp when the assessment was computed"
    )
    # Layer 5 / Step 7 — optional safe provenance for evidence-derived
    # facts. When None, the assessment was computed without evidence
    # integration (e.g. no persisted evidence existed).
    evidence_provenance: dict[str, Any] | None = Field(
        None,
        description=(
            "Safe provenance for evidence-derived facts: "
            "{facts, provenance, summary}. Contains NO raw OCR / PII."
        ),
    )

    model_config = ConfigDict(extra="forbid")
