"""Evidence → RiskEngine adapter — the ONLY bridge between Layer 5
(persisted DocumentEvidence + EvidenceQuality) and Layer 4 (RiskEngine).

Layer 5 / Step 7

ARCHITECTURAL BOUNDARY (CRITICAL):
- This module NEVER calculates risk_score, risk_level, alert severity,
  statutory recommendation, or acquisition decision.
- It ONLY converts persisted evidence into SAFE, deterministic,
  provenance-preserving FACTS that the existing RiskEngine rules can
  optionally consult.
- The RiskEngine remains the SINGLE AUTHORITATIVE risk calculator.

DESIGN:
- The adapter receives a list of (DocumentEvidence, EvidenceQualitySnapshot)
  pairs for a parcel — already loaded by the engine.
- It quality-gates each evidence: only ``high`` and ``medium`` quality
  evidence is eligible to contribute facts.
- For each eligible evidence, it extracts a small set of SAFE boolean
  facts (e.g. ``evidence_owner_name_present=True``) — never raw values,
  never Aadhaar/PAN, never raw OCR text.
- It records excluded evidence + the exclusion reason in a provenance
  dict — so the risk assessment is fully auditable.
- The output is a single ``EvidenceAdapterResult`` containing:
    * ``facts``: dict[str, Any] of safe evidence-derived facts
    * ``provenance``: list of per-evidence provenance records
    * ``excluded``: list of (evidence_id, reason) pairs

DETERMINISM:
- Same evidence + same quality → same facts + same provenance, always.
- No randomness. No LLM. No external API. No probabilistic inference.

NO FALSE CAUSALITY:
- The adapter does NOT claim "document exists → parcel is risky".
- It does NOT claim "low quality → high risk".
- It does NOT claim "no document → legal violation".
- It only exposes eligible factual inputs; the RiskEngine evaluates them.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.intelligence.evidence_quality import EvidenceQualitySnapshot
from app.models.document_evidence import DocumentEvidence

# ---------------------------------------------------------------------------
# Quality gating — which quality tiers are eligible to contribute facts
# ---------------------------------------------------------------------------

# Per the Step 7 spec: "Define explicitly which evidence statuses are
# eligible for which RiskEngine inputs."
#
# Design decision (DOCUMENTED — not invented silently):
#   - ``high``    → ELIGIBLE. Confidence ≥ 0.85, validation passed,
#                   all expected fields extracted.
#   - ``medium``  → ELIGIBLE. Confidence ≥ 0.60, validation passed or
#                   incomplete. Still trustworthy enough to contribute
#                   boolean presence facts.
#   - ``low``     → EXCLUDED. Confidence < 0.60 or validation invalid.
#                   The extraction is too unreliable to inform risk.
#   - ``insufficient`` → EXCLUDED. No usable data (uncertain validation
#                   or real-unavailable provider).
#
# Rationale: evidence quality is NOT a risk score. Excluding low-quality
# evidence does NOT raise risk — it simply means the RiskEngine falls
# back to its existing Layer 4 behaviour (which already handles missing
# data via the existing 32 rules).
ELIGIBLE_QUALITY_STATUSES = frozenset({"high", "medium"})

# Exclusion reasons (deterministic strings, recorded in provenance)
EXCLUSION_REASON_LOW_QUALITY = "quality_status=low"
EXCLUSION_REASON_INSUFFICIENT = "quality_status=insufficient"
EXCLUSION_REASON_NO_EVIDENCE = "no_persisted_evidence"
EXCLUSION_REASON_UNKNOWN_DOCUMENT_TYPE = "unknown_document_type"
EXCLUSION_REASON_NO_FIELDS = "no_extracted_fields"


# ---------------------------------------------------------------------------
# Safe fact keys — the ONLY evidence-derived facts the adapter may emit
# ---------------------------------------------------------------------------

# These are intentionally BOOLEAN presence flags — they say "the evidence
# contains a value for this field", NOT "the value is legally true".
# The RiskEngine rules consume these flags; they never consume the raw
# values.
#
# The mapping is keyed by extracted field name → safe fact key.
# Only fields that the existing extractor actually produces are listed
# here. The adapter does NOT invent new field names.
_SAFE_FACT_KEYS: dict[str, str] = {
    "owner_name": "evidence_owner_name_present",
    "survey_number": "evidence_survey_number_present",
    "area": "evidence_area_present",
    "registration_date": "evidence_registration_date_present",
    "registration_number": "evidence_registration_number_present",
    "government_id_present": "evidence_government_id_verified",
    "mutation_number": "evidence_mutation_number_present",
    "from_owner": "evidence_from_owner_present",
    "to_owner": "evidence_to_owner_present",
    "mutation_type": "evidence_mutation_type_present",
    "mutation_date": "evidence_mutation_date_present",
    "award_number": "evidence_award_number_present",
    "award_date": "evidence_award_date_present",
    "award_amount": "evidence_award_amount_present",
    "authority": "evidence_award_authority_present",
    "notice_number": "evidence_notice_number_present",
    "issued_by": "evidence_notice_issued_by_present",
    "case_number": "evidence_case_number_present",
    "court": "evidence_court_present",
    "status": "evidence_document_status_present",
    "mortgagor": "evidence_mortgagor_present",
    "mortgagee": "evidence_mortgagee_present",
    "mortgage_amount": "evidence_mortgage_amount_present",
    "payment_reference": "evidence_payment_reference_present",
    "payment_date": "evidence_payment_date_present",
    "amount": "evidence_payment_amount_present",
}


# ---------------------------------------------------------------------------
# Result dataclasses
# ---------------------------------------------------------------------------


@dataclass
class EvidenceProvenanceRecord:
    """Provenance for ONE evidence record considered by the adapter."""

    evidence_id: int
    document_id: int
    version: int
    document_type: str
    provider: str
    extraction_version: str
    quality_status: str
    confidence: float
    eligible: bool
    exclusion_reason: str | None = None
    contributed_facts: list[str] = field(default_factory=list)


@dataclass
class EvidenceAdapterResult:
    """The output of the evidence adapter — safe facts + provenance.

    This is NOT a risk score. It is a set of boolean presence flags
    derived from eligible persisted evidence, plus full provenance for
    auditability.
    """

    # Safe evidence-derived facts (boolean presence flags).
    # Keys are from _SAFE_FACT_KEYS; values are True (never False —
    # absence of a fact means the field was not extracted or the
    # evidence was excluded).
    facts: dict[str, bool] = field(default_factory=dict)

    # Per-evidence provenance — one record per evidence considered
    # (including excluded ones, so the audit trail is complete).
    provenance: list[EvidenceProvenanceRecord] = field(default_factory=list)

    # Summary counts for quick audit
    total_evidence_considered: int = 0
    eligible_evidence_count: int = 0
    excluded_evidence_count: int = 0

    @property
    def provenance_safe_dicts(self) -> list[dict[str, Any]]:
        """Return provenance as a list of JSON-safe dicts.

        Convenience property so the RiskEngine can attach provenance
        directly to ParcelFacts without re-serializing.
        """
        return [
            {
                "evidence_id": p.evidence_id,
                "document_id": p.document_id,
                "version": p.version,
                "document_type": p.document_type,
                "provider": p.provider,
                "extraction_version": p.extraction_version,
                "quality_status": p.quality_status,
                "confidence": round(p.confidence, 4),
                "eligible": p.eligible,
                "exclusion_reason": p.exclusion_reason,
                "contributed_facts": list(p.contributed_facts),
            }
            for p in self.provenance
        ]

    def to_safe_dict(self) -> dict[str, Any]:
        """Serialize to a JSON-safe dict for inclusion in the risk
        assessment's explanation JSON.

        CRITICAL: this dict contains NO raw OCR text, NO field values,
        NO Aadhaar/PAN. Only safe metadata + boolean presence flags.
        """
        return {
            "facts": dict(self.facts),
            "provenance": self.provenance_safe_dicts,
            "summary": {
                "total_evidence_considered": self.total_evidence_considered,
                "eligible_evidence_count": self.eligible_evidence_count,
                "excluded_evidence_count": self.excluded_evidence_count,
            },
        }


# ---------------------------------------------------------------------------
# Pure functions — deterministic, no DB, no network, no AI
# ---------------------------------------------------------------------------


def adapt_evidence(
    evidence_with_quality: list[
        tuple[DocumentEvidence, EvidenceQualitySnapshot | None]
    ],
) -> EvidenceAdapterResult:
    """Convert persisted evidence + quality snapshots into safe facts.

    Pure function. Deterministic. No DB writes. No network. No LLM.

    Args:
        evidence_with_quality: list of (DocumentEvidence, quality) pairs.
            The quality may be None if the quality service could not
            compute a snapshot (e.g. unknown document type). Such
            evidence is excluded with reason ``EXCLUSION_REASON_INSUFFICIENT``.

    Returns:
        EvidenceAdapterResult — safe facts + full provenance.
    """
    result = EvidenceAdapterResult()
    result.total_evidence_considered = len(evidence_with_quality)

    for evidence, quality in evidence_with_quality:
        provenance = EvidenceProvenanceRecord(
            evidence_id=int(evidence.id),  # type: ignore[arg-type]
            document_id=int(evidence.document_id),  # type: ignore[arg-type]
            version=int(evidence.version),  # type: ignore[arg-type]
            document_type=str(evidence.document_type),
            provider=str(evidence.provider),
            extraction_version=str(evidence.extraction_version),
            quality_status=quality.quality_status if quality else "unknown",
            confidence=float(quality.quality.confidence) if quality else 0.0,
            eligible=False,
        )

        # Quality gate — exclude if quality is None or not eligible
        if quality is None:
            provenance.exclusion_reason = EXCLUSION_REASON_INSUFFICIENT
            result.excluded_evidence_count += 1
            result.provenance.append(provenance)
            continue

        if quality.quality_status not in ELIGIBLE_QUALITY_STATUSES:
            provenance.exclusion_reason = f"quality_status={quality.quality_status}"
            result.excluded_evidence_count += 1
            result.provenance.append(provenance)
            continue

        # Eligible — extract safe boolean presence facts
        fields_dict = _coerce_fields(evidence)
        if not fields_dict:
            provenance.exclusion_reason = EXCLUSION_REASON_NO_FIELDS
            result.excluded_evidence_count += 1
            result.provenance.append(provenance)
            continue

        provenance.eligible = True
        result.eligible_evidence_count += 1

        for field_name, safe_fact_key in _SAFE_FACT_KEYS.items():
            field_obj = fields_dict.get(field_name)
            if field_obj is None:
                continue
            value = _extract_field_value(field_obj)
            if value is not None:
                # Set the safe fact to True. We never set False —
                # absence of the key means "not present".
                result.facts[safe_fact_key] = True
                provenance.contributed_facts.append(safe_fact_key)

        result.provenance.append(provenance)

    return result


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _coerce_fields(evidence: DocumentEvidence) -> dict[str, Any]:
    """Return the evidence's fields as a plain dict.

    The ``fields`` JSONB column comes back as a dict[str, Any] from
    PostgreSQL. From SQLite (tests) it may also be a dict. We pass it
    through unchanged.
    """
    fields = getattr(evidence, "fields", None)
    if fields is None:
        return {}
    if isinstance(fields, dict):
        return fields
    # Defensive — should never happen
    return {}


def _extract_field_value(field_obj: Any) -> Any:
    """Extract the field_value from either a Pydantic ExtractedField
    or a plain dict (from JSONB)."""
    if isinstance(field_obj, dict):
        return field_obj.get("field_value")
    # Pydantic model
    return getattr(field_obj, "field_value", None)


def is_evidence_eligible(quality_status: str) -> bool:
    """Return True if the given quality_status is eligible to contribute
    facts to the RiskEngine.

    Pure function — used by tests + the engine to gate evidence.
    """
    return quality_status in ELIGIBLE_QUALITY_STATUSES
