"""Pydantic models for the Decision Intelligence Snapshot.

These are pure data containers — no database interaction. The
DecisionEngine produces a ``DecisionIntelligenceSnapshot`` and the
API layer returns it to the caller.

Layer 6 / Step 2 — based on the approved architecture in
docs/LAYER6_DECISION_INTELLIGENCE_ARCHITECTURE.md §7.

CRITICAL: These models contain NO risk_score recalculation, NO legal
conclusions, NO raw OCR/PII. Only safe references + boolean flags.
"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class FactorProvenance(BaseModel):
    """Provenance for a single decision factor."""

    risk_dimension: str | None = Field(
        None, description="RiskEngine dimension key (e.g. 'ownership')"
    )
    risk_findings: list[str] = Field(
        default_factory=list,
        description="Rule IDs from RiskFindings: ['OWN-001', 'OWN-003']",
    )
    evidence_ids: list[int] = Field(
        default_factory=list,
        description="Supporting DocumentEvidence IDs",
    )
    alert_ids: list[int] = Field(
        default_factory=list,
        description="Related Alert IDs",
    )

    model_config = ConfigDict(extra="forbid")


class DecisionFactor(BaseModel):
    """One factor contributing to the decision state."""

    factor_key: str = Field(
        ..., description="Factor identifier: 'ownership', 'litigation', etc."
    )
    factor_label: str = Field(
        ..., description="Human-readable label: 'Ownership / Title'"
    )
    classification: str = Field(
        ...,
        description="blocking / review / informational",
    )
    status: str = Field(
        ...,
        description="verified_clear / verified_risk / not_verified / insufficient_data",
    )
    risk_score: int | None = Field(
        None, ge=0, le=100, description="RiskEngine dimension score (if available)"
    )
    risk_level: str | None = Field(
        None, description="RiskEngine dimension risk level (if available)"
    )
    findings_count: int = Field(
        0, ge=0, description="Number of RiskFindings in this dimension"
    )
    critical_findings: int = Field(
        0, ge=0, description="Findings with severity high or critical"
    )
    missing_data: list[str] = Field(
        default_factory=list,
        description="Names of missing input fields from RiskEngine",
    )
    evidence_verified: bool = Field(
        False, description="Is there eligible evidence for this factor?"
    )
    evidence_quality: str | None = Field(
        None,
        description="Evidence quality: high/medium/low/insufficient (or None if no evidence)",
    )
    description: str = Field(
        "", description="Neutral explanation of this factor's status"
    )
    provenance: FactorProvenance = Field(
        default_factory=FactorProvenance,  # type: ignore[arg-type]
        description="Traceability for this factor",
    )

    model_config = ConfigDict(extra="forbid")


class BlockingCondition(BaseModel):
    """A condition that blocks decision readiness."""

    condition: str = Field(..., description="Condition identifier")
    source: str = Field(..., description="risk_assessment / alert / procedural")
    detail: str = Field(..., description="Neutral description")
    risk_assessment_id: int | None = None
    alert_id: int | None = None

    model_config = ConfigDict(extra="forbid")


class UnresolvedCondition(BaseModel):
    """A condition that is not blocking but requires attention."""

    condition: str = Field(..., description="Condition identifier")
    source: str = Field(
        ..., description="risk_assessment / alert / evidence / procedural"
    )
    detail: str = Field(..., description="Neutral description")
    risk_assessment_id: int | None = None

    model_config = ConfigDict(extra="forbid")


class EvidenceReference(BaseModel):
    """Safe reference to supporting evidence."""

    evidence_id: int
    document_id: int
    version: int
    document_type: str
    quality_status: str
    confidence: float
    eligible: bool

    model_config = ConfigDict(extra="forbid")


class RiskReference(BaseModel):
    """Reference to the latest RiskAssessment used."""

    risk_assessment_id: int
    risk_score: int
    risk_level: str
    confidence: float
    assessed_at: datetime

    model_config = ConfigDict(extra="forbid")


class AlertReference(BaseModel):
    """Summary of active alerts."""

    active_alert_count: int = Field(0, ge=0)
    alert_types: list[str] = Field(default_factory=list)
    max_severity: str | None = Field(
        None,
        description="critical / high / medium / low / None",
    )

    model_config = ConfigDict(extra="forbid")


class EvidenceSummary(BaseModel):
    """Summary of evidence coverage for the parcel."""

    total_documents: int = Field(0, ge=0)
    documents_with_evidence: int = Field(0, ge=0)
    documents_with_eligible_evidence: int = Field(0, ge=0)
    average_confidence: float = Field(0.0, ge=0.0, le=1.0)
    quality_distribution: dict[str, int] = Field(
        default_factory=lambda: {
            "high": 0,
            "medium": 0,
            "low": 0,
            "insufficient": 0,
        }
    )

    model_config = ConfigDict(extra="forbid")


class DecisionProvenance(BaseModel):
    """Full provenance for the decision snapshot."""

    risk_assessment_id: int | None = Field(
        None, description="Latest RiskAssessment ID used"
    )
    risk_assessment_assessed_at: datetime | None = Field(
        None, description="When the RiskAssessment was computed"
    )
    evidence_ids_considered: list[int] = Field(
        default_factory=list,
        description="All DocumentEvidence IDs considered",
    )
    evidence_versions: dict[str, int] = Field(
        default_factory=dict,
        description="Map of evidence_id (string) → version",
    )
    alert_ids: list[int] = Field(
        default_factory=list,
        description="Active Alert IDs at decision time",
    )
    methodology_version: str = Field(..., description="Decision methodology version")
    engine_version: str = Field(..., description="Decision engine version identifier")

    model_config = ConfigDict(extra="forbid")


class DecisionIntelligenceSnapshot(BaseModel):
    """The output of the Decision Intelligence Engine.

    Computed on-demand from authoritative upstream data.
    Contains NO risk_score recalculation, NO legal conclusions,
    NO raw OCR/PII. Safe for API responses + audit logs.
    """

    # --- Identity ---
    parcel_id: str = Field(..., description="Business parcel_id (e.g. 'PARC001')")
    parcel_internal_id: int = Field(..., description="parcels.id PK")
    generated_at: datetime = Field(..., description="UTC timestamp of this computation")

    # --- Decision State ---
    decision_state: str = Field(
        ...,
        description="BLOCKED / INSUFFICIENT_INFORMATION / REVIEW_REQUIRED / READY_FOR_REVIEW",
    )
    decision_summary: str = Field(..., description="Neutral, evidence-backed text")

    # --- Decision Factors ---
    decision_factors: list[DecisionFactor] = Field(default_factory=list)

    # --- Blocking / Unresolved ---
    blocking_conditions: list[BlockingCondition] = Field(default_factory=list)
    unresolved_conditions: list[UnresolvedCondition] = Field(default_factory=list)

    # --- Supporting Evidence ---
    supporting_evidence: list[EvidenceReference] = Field(default_factory=list)

    # --- References ---
    risk_reference: RiskReference | None = Field(
        None, description="Latest RiskAssessment reference (None if no assessment)"
    )
    alert_reference: AlertReference = Field(
        default_factory=AlertReference,  # type: ignore[arg-type]
        description="Active alert summary",
    )
    evidence_reference: EvidenceSummary = Field(
        default_factory=EvidenceSummary,  # type: ignore[arg-type]
        description="Evidence coverage summary",
    )

    # --- Provenance ---
    provenance: DecisionProvenance = Field(..., description="Full traceability")

    # --- Confidence ---
    data_completeness: float = Field(
        0.0,
        ge=0.0,
        le=1.0,
        description="Deterministic data completeness (0.0-1.0)",
    )
    methodology_version: str = Field(..., description="Decision methodology version")

    model_config = ConfigDict(extra="forbid")
