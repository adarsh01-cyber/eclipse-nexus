"""Evidence Quality — deterministic, pure-function quality assessment.

Layer 5 / Step 5 — produces a SAFE, DETERMINISTIC, STRUCTURED
EVIDENCE CONTRACT intended for a FUTURE RiskEngine integration
(not implemented in this step).

Design principles:

* **Deterministic** — same evidence → same quality, always.
* **Pure functions** — no DB writes, no network calls, no LLM, no AI.
* **Read-only** — quality is computed from existing ``DocumentEvidence``
  rows; nothing is mutated, nothing is persisted.
* **Evidence-only** — never imports or modifies the RiskEngine,
  RiskAssessment, Alert, or parcels.risk_score.
* **Honest** — never fabricates page numbers, source text, or field
  values. ``page=None`` is legitimate (per Step 2 contract) and does
  NOT lower provenance completeness.

Thresholds (DOCUMENTED — not invented silently):

* ``HIGH_CONFIDENCE_THRESHOLD = 0.85`` — reused from
  ``app/intelligence/config.py`` (Step 2). Marks the threshold above
  which the OCR provider considers an extraction "high confidence".
* ``MEDIUM_CONFIDENCE_THRESHOLD = 0.60`` — new in Step 5.
  Below high but above low. Used by the quality-status derivation.
  Chosen to mirror the Layer 4 ALERT_THRESHOLD/100 ratio (60%).
* ``LOW_CONFIDENCE_THRESHOLD = 0.30`` — new in Step 5.
  Below medium. Anything below 0.30 is treated as "insufficient".
  0.30 was chosen because a confidence below 30% means the OCR
  provider found almost nothing usable in the document.

Quality status derivation (deterministic, 4-tier):

* ``high``        — confidence ≥ 0.85 AND validation == "valid"
                   AND field_completeness == 1.0
* ``medium``      — confidence ≥ 0.60 AND validation in
                   {"valid", "incomplete"}
* ``low``         — confidence ≥ 0.30 OR validation == "invalid"
* ``insufficient``— everything else (incl. validation == "uncertain"
                   or provider == "real-unavailable")

These four tiers intentionally use names distinct from the Layer 4
risk levels ("low"/"medium"/"high"/"critical") to make it impossible
to confuse an evidence-quality tier with a risk level.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.intelligence.config import HIGH_CONFIDENCE_THRESHOLD
from app.intelligence.extractor import get_expected_fields
from app.intelligence.models import ExtractedField

# ---------------------------------------------------------------------------
# Thresholds — documented, not invented
# ---------------------------------------------------------------------------

# Reused from Step 2 — marks the boundary between "high confidence"
# extractions and lower-confidence ones.
CONFIDENCE_HIGH = HIGH_CONFIDENCE_THRESHOLD  # 0.85

# New in Step 5. Below high but above low.
# 0.60 was chosen to mirror Layer 4's ALERT_THRESHOLD / 100 ratio.
CONFIDENCE_MEDIUM = 0.60

# New in Step 5. Anything below this is treated as "insufficient".
# 0.30 means the OCR found almost nothing usable.
CONFIDENCE_LOW = 0.30

# Quality status values (intentionally distinct from Layer 4 risk levels).
QUALITY_HIGH = "high"
QUALITY_MEDIUM = "medium"
QUALITY_LOW = "low"
QUALITY_INSUFFICIENT = "insufficient"

QUALITY_STATUSES = frozenset(
    {QUALITY_HIGH, QUALITY_MEDIUM, QUALITY_LOW, QUALITY_INSUFFICIENT}
)

# Providers considered "real" — i.e. extracted from an actual file.
REAL_PROVIDERS = frozenset({"pdf-text", "tesseract", "text-file"})


# ---------------------------------------------------------------------------
# Pydantic models — the safe structured evidence contract
# ---------------------------------------------------------------------------


class EvidenceQualityDimensions(BaseModel):
    """Per-dimension quality metrics. All values are deterministic."""

    confidence: float = Field(
        ..., ge=0.0, le=1.0, description="OCR extraction confidence (0.0-1.0)"
    )
    validation: str = Field(
        ...,
        description="Validation status: valid / invalid / incomplete / uncertain",
    )
    field_completeness: float = Field(
        ..., ge=0.0, le=1.0, description="Ratio of extracted fields to expected fields"
    )
    provenance_completeness: float = Field(
        ...,
        ge=0.0,
        le=1.0,
        description="Ratio of fields with source_text to total extracted fields",
    )

    model_config = ConfigDict(extra="forbid")


class EvidenceQualitySnapshot(BaseModel):
    """The safe structured evidence contract.

    Intended for FUTURE RiskEngine consumption. Contains NO risk_score,
    NO risk_level, NO risk_assessment_id, NO statutory_recommendation,
    NO alert information.

    This contract is EVIDENCE-ONLY.
    """

    evidence_id: int = Field(..., description="DocumentEvidence.id (PK)")
    document_id: int = Field(..., description="FK to documents.id")
    parcel_id: int = Field(..., description="FK to parcels.id")
    version: int = Field(..., ge=1, description="Per-document 1-based version")
    document_type: str = Field(..., description="Copied from documents.document_type")
    provider: str = Field(
        ...,
        description=(
            "OCR provider used: mock / mock-fallback / pdf-text / "
            "tesseract / text-file / real-unavailable"
        ),
    )
    extraction_version: str = Field(
        ..., description="Schema/algorithm version that produced the evidence"
    )
    quality: EvidenceQualityDimensions
    quality_status: str = Field(
        ...,
        description=(
            "Derived quality tier: high / medium / low / insufficient "
            "(distinct from Layer 4 risk levels)"
        ),
    )
    assessed_at: datetime = Field(
        ..., description="UTC timestamp when quality was calculated"
    )
    # validation_errors is included because it is part of the existing
    # evidence schema — it is informational, not a risk dimension.
    validation_errors: list[str] = Field(
        default_factory=list,
        description="Validation error descriptions (from the evidence record)",
    )

    model_config = ConfigDict(extra="forbid")


class ParcelEvidenceQualitySummary(BaseModel):
    """Parcel-level aggregate of evidence quality.

    Aggregates the LATEST evidence per document for a parcel. Does NOT
    convert to "parcel risk" or "acquisition risk" — this remains
    document evidence quality.
    """

    parcel_id: int
    total_documents: int = Field(..., ge=0)
    documents_with_evidence: int = Field(..., ge=0)
    documents_valid: int = Field(..., ge=0)
    documents_incomplete: int = Field(..., ge=0)
    documents_uncertain: int = Field(..., ge=0)
    documents_invalid: int = Field(..., ge=0)
    average_confidence: float = Field(
        ...,
        ge=0.0,
        le=1.0,
        description="Mean confidence across documents with evidence",
    )
    quality_status_counts: dict[str, int] = Field(
        ...,
        description=(
            "Count of documents by quality_status: " "{high, medium, low, insufficient}"
        ),
    )
    documents: list[EvidenceQualitySnapshot] = Field(
        default_factory=list,
        description="One quality snapshot per document (only for documents with evidence)",
    )

    model_config = ConfigDict(extra="forbid")


# ---------------------------------------------------------------------------
# Pure functions — deterministic, no DB, no network, no AI
# ---------------------------------------------------------------------------


def calculate_field_completeness(
    fields: dict[str, ExtractedField | dict[str, Any]],
    document_type: str,
) -> float:
    """Return the ratio of extracted (non-null) fields to expected fields.

    ``fields`` may be either:
      - a dict of ``ExtractedField`` Pydantic objects (from the
        in-memory ``ExtractionResult``), OR
      - a dict of plain dicts (from the persisted JSONB column —
        the row's ``.fields`` attribute after a session refresh).

    Both shapes carry ``field_value`` at the same key path.

    Completeness is calculated against the EXPECTED field set for the
    document type (from ``extractor.get_expected_fields``). Fields that
    the extractor does not look for are NOT counted against completeness.

    Returns:
      - 1.0 if every expected field has a non-null value.
      - 0.0 if no expected fields were extracted.
      - ratio otherwise.
      - 0.0 if the document type is unknown (no expected fields).
    """
    expected = get_expected_fields(document_type)
    if not expected:
        # Unknown document type — the extractor defines no expected
        # fields. Completeness is undefined → 0.0.
        return 0.0

    found = 0
    for name in expected:
        f = fields.get(name)
        if f is None:
            continue
        # Support both Pydantic models and plain dicts.
        value = (
            getattr(f, "field_value", None)
            if not isinstance(f, dict)
            else f.get("field_value")
        )
        if value is not None:
            found += 1
    return round(found / len(expected), 4)


def calculate_provenance_completeness(
    fields: dict[str, ExtractedField | dict[str, Any]],
) -> float:
    """Return the ratio of extracted fields that have ``source_text``.

    A null ``page`` is legitimate per the Step 2 contract and does NOT
    lower provenance completeness. Only ``source_text`` is required
    for provenance.

    Returns:
      - 1.0 if every extracted field has source_text.
      - 0.0 if no extracted fields have source_text (or no fields).
      - ratio otherwise.

    This function only considers fields that were actually extracted
    (``field_value`` is not None). Missing fields are NOT counted
    against provenance completeness — they have nothing to prove.
    """
    extracted = [f for f in fields.values() if _field_value(f) is not None]
    if not extracted:
        return 0.0
    with_source = sum(1 for f in extracted if _source_text(f) is not None)
    return round(with_source / len(extracted), 4)


def derive_quality_status(
    confidence: float,
    validation_status: str,
    field_completeness: float,
    provider: str,
) -> str:
    """Derive the quality_status string from the quality dimensions.

    Deterministic. Same inputs → same output, always.

    The 4 tiers (high / medium / low / insufficient) intentionally use
    names distinct from the Layer 4 risk levels (low / medium / high /
    critical) so they cannot be confused.
    """
    # "real-unavailable" means the OCR provider found nothing — there
    # is no evidence to assess. Always insufficient.
    if provider == "real-unavailable":
        return QUALITY_INSUFFICIENT

    # "uncertain" validation means the validator had no data to check
    # (every field was None). Always insufficient.
    if validation_status == "uncertain":
        return QUALITY_INSUFFICIENT

    # High tier: high confidence + valid + complete.
    if (
        confidence >= CONFIDENCE_HIGH
        and validation_status == "valid"
        and field_completeness >= 1.0
    ):
        return QUALITY_HIGH

    # Medium tier: at least medium confidence + valid/incomplete.
    if confidence >= CONFIDENCE_MEDIUM and validation_status in {"valid", "incomplete"}:
        return QUALITY_MEDIUM

    # Low tier: at least low confidence OR explicit invalid.
    if confidence >= CONFIDENCE_LOW or validation_status == "invalid":
        return QUALITY_LOW

    # Everything else.
    return QUALITY_INSUFFICIENT


def assess_evidence_quality(
    *,
    evidence_id: int,
    document_id: int,
    parcel_id: int,
    version: int,
    document_type: str,
    provider: str,
    extraction_version: str,
    confidence: float,
    validation_status: str,
    validation_errors: list[str] | None,
    fields: dict[str, ExtractedField | dict[str, Any]],
    assessed_at: datetime | None = None,
) -> EvidenceQualitySnapshot:
    """Compute the quality snapshot for ONE evidence record.

    Pure function. No DB writes. No network. No AI.

    Args:
        evidence_id, document_id, parcel_id, version, document_type,
        provider, extraction_version, confidence, validation_status,
        validation_errors, fields: straight from the ``DocumentEvidence``
        row (or the in-memory ``ExtractionResult``).
        assessed_at: optional override (defaults to ``datetime.now(UTC)``).

    Returns:
        ``EvidenceQualitySnapshot`` — the safe structured evidence
        contract.
    """
    # Clamp confidence to [0.0, 1.0] defensively.
    safe_confidence = max(0.0, min(1.0, float(confidence)))

    field_completeness = calculate_field_completeness(fields, document_type)
    provenance_completeness = calculate_provenance_completeness(fields)
    quality_status = derive_quality_status(
        confidence=safe_confidence,
        validation_status=validation_status,
        field_completeness=field_completeness,
        provider=provider,
    )

    return EvidenceQualitySnapshot(
        evidence_id=evidence_id,
        document_id=document_id,
        parcel_id=parcel_id,
        version=version,
        document_type=document_type,
        provider=provider,
        extraction_version=extraction_version,
        quality=EvidenceQualityDimensions(
            confidence=safe_confidence,
            validation=validation_status,
            field_completeness=field_completeness,
            provenance_completeness=provenance_completeness,
        ),
        quality_status=quality_status,
        assessed_at=assessed_at or datetime.now(UTC),
        validation_errors=list(validation_errors or []),
    )


def assess_parcel_evidence_quality(
    parcel_id: int,
    snapshots: list[EvidenceQualitySnapshot],
    total_documents: int,
) -> ParcelEvidenceQualitySummary:
    """Aggregate per-document quality snapshots into a parcel summary.

    Pure function. No DB writes. The caller is responsible for
    fetching the snapshots (typically via the persistence service's
    ``get_parcel_evidence`` method + ``assess_evidence_quality`` for
    each latest evidence).

    Args:
        parcel_id: the parcel PK.
        snapshots: one ``EvidenceQualitySnapshot`` per document that
            has evidence. Documents without evidence are NOT included
            in this list (but ``total_documents`` reflects them).
        total_documents: total number of documents on the parcel
            (including those without evidence).

    Returns:
        ``ParcelEvidenceQualitySummary`` — read-only, evidence-only.
    """
    documents_with_evidence = len(snapshots)
    documents_valid = sum(1 for s in snapshots if s.quality.validation == "valid")
    documents_incomplete = sum(
        1 for s in snapshots if s.quality.validation == "incomplete"
    )
    documents_uncertain = sum(
        1 for s in snapshots if s.quality.validation == "uncertain"
    )
    documents_invalid = sum(1 for s in snapshots if s.quality.validation == "invalid")

    if snapshots:
        average_confidence = round(
            sum(s.quality.confidence for s in snapshots) / len(snapshots), 4
        )
    else:
        average_confidence = 0.0

    quality_status_counts = {status: 0 for status in QUALITY_STATUSES}
    for s in snapshots:
        if s.quality_status in quality_status_counts:
            quality_status_counts[s.quality_status] += 1

    return ParcelEvidenceQualitySummary(
        parcel_id=parcel_id,
        total_documents=total_documents,
        documents_with_evidence=documents_with_evidence,
        documents_valid=documents_valid,
        documents_incomplete=documents_incomplete,
        documents_uncertain=documents_uncertain,
        documents_invalid=documents_invalid,
        average_confidence=average_confidence,
        quality_status_counts=quality_status_counts,
        documents=snapshots,
    )


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _field_value(f: ExtractedField | dict[str, Any]) -> Any:
    """Return the field_value from either a Pydantic model or a dict."""
    if isinstance(f, dict):
        return f.get("field_value")
    return getattr(f, "field_value", None)


def _source_text(f: ExtractedField | dict[str, Any]) -> str | None:
    """Return the source_text from either a Pydantic model or a dict."""
    if isinstance(f, dict):
        return f.get("source_text")
    return getattr(f, "source_text", None)
