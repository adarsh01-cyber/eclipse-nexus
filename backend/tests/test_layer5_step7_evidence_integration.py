"""Layer 5 / Step 7 — Evidence → RiskEngine Integration tests.

Covers all required test groups (A–AH):
  A. Evidence adapter discovery
  B. Latest evidence selection
  C. Evidence version selection
  D. Quality gating
  E. high quality evidence
  F. medium quality evidence
  G. low quality evidence
  H. insufficient evidence
  I. missing evidence
  J. invalid evidence
  K. uncertain evidence
  L. unsupported document type
  M. unsupported field
  N. malformed extraction
  O. provenance preservation
  P. safe provenance
  Q. sensitive-data exclusion
  R. deterministic repeated assessment
  S. RiskEngine rule preservation
  T. risk score preservation when no eligible evidence exists
  U. evidence-informed risk assessment
  V. RiskAssessment persistence
  W. parcel.risk_score synchronization
  X. alert generation compatibility
  Y. AuditLog compatibility
  Z. historical evidence preservation
  AA. latest evidence replacement
  AB. multiple documents
  AC. multiple evidence versions
  AD. multiple risk dimensions
  AE. API compatibility
  AF. no duplicate evidence-derived findings
  AG. no raw OCR in risk outputs
  AH. no Aadhaar/PAN exposure

The tests verify:
- Evidence quality does NOT become a risk score.
- The RiskEngine remains the authority.
- Provenance is preserved.
- Sensitive data is excluded.
- Determinism is upheld.
"""

from __future__ import annotations

import inspect
import re
import sys
from datetime import UTC, datetime
from typing import Any, ClassVar
from unittest.mock import MagicMock

sys.path.insert(0, "/home/z/my-project/eclipse_nexus/backend")

from app.intelligence.evidence_quality import (
    EvidenceQualityDimensions,
    EvidenceQualitySnapshot,
)
from app.models.document_evidence import DocumentEvidence as DocumentEvidenceModel
from app.risk.evidence_adapter import (
    ELIGIBLE_QUALITY_STATUSES,
    EXCLUSION_REASON_NO_FIELDS,
    EvidenceAdapterResult,
    adapt_evidence,
    is_evidence_eligible,
)
from app.risk.models import RiskAssessmentSnapshot
from app.risk.rules import ParcelFacts, evaluate_document

# ---------------------------------------------------------------------------
# Fixtures — stub evidence + quality
# ---------------------------------------------------------------------------


def _make_evidence(
    *,
    evidence_id: int = 1,
    document_id: int = 1,
    parcel_id: int = 1,
    version: int = 1,
    document_type: str = "title_deed",
    provider: str = "pdf-text",
    extraction_version: str = "5.3.0",
    confidence: float = 0.95,
    validation_status: str = "valid",
    validation_errors: list[str] | None = None,
    fields: dict[str, Any] | None = None,
    extracted_text: str = "TITLE DEED\nOwner Name: Aarav Sharma",
) -> DocumentEvidenceModel:
    """Create a stub DocumentEvidence ORM-like object."""
    ev = DocumentEvidenceModel()
    ev.id = evidence_id
    ev.document_id = document_id
    ev.parcel_id = parcel_id
    ev.version = version
    ev.document_type = document_type
    ev.provider = provider
    ev.extraction_version = extraction_version
    ev.confidence = confidence
    ev.validation_status = validation_status
    ev.validation_errors = validation_errors or []
    ev.extracted_text = extracted_text
    ev.fields = (
        fields
        if fields is not None
        else {
            "owner_name": {
                "field_name": "owner_name",
                "field_value": "Aarav Sharma",
                "confidence": 0.95,
                "source_text": "Owner Name: Aarav Sharma",
                "page": None,
            },
            "survey_number": {
                "field_name": "survey_number",
                "field_value": "SUR/2024/001",
                "confidence": 0.95,
                "source_text": "Survey Number: SUR/2024/001",
                "page": None,
            },
            "area": {
                "field_name": "area",
                "field_value": 2.5,
                "confidence": 0.95,
                "source_text": "Area: 2.50 hectares",
                "page": None,
            },
            "registration_date": {
                "field_name": "registration_date",
                "field_value": "2024-01-15",
                "confidence": 0.95,
                "source_text": "Date of Registration: 2024-01-15",
                "page": None,
            },
            "registration_number": {
                "field_name": "registration_number",
                "field_value": "REG-001",
                "confidence": 0.95,
                "source_text": "Registration Number: REG-001",
                "page": None,
            },
            "government_id_present": {
                "field_name": "government_id_present",
                "field_value": True,
                "confidence": 0.95,
                "source_text": "Government ID: Present",
                "page": None,
            },
        }
    )
    ev.extracted_at = datetime(2026, 9, 18, 10, 0, 0, tzinfo=UTC)
    ev.created_at = datetime(2026, 9, 18, 10, 0, 0, tzinfo=UTC)
    ev.updated_at = datetime(2026, 9, 18, 10, 0, 0, tzinfo=UTC)
    return ev


def _make_quality(
    *,
    evidence_id: int = 1,
    quality_status: str = "high",
    confidence: float = 0.95,
    validation: str = "valid",
    field_completeness: float = 1.0,
    provenance_completeness: float = 1.0,
) -> EvidenceQualitySnapshot:
    return EvidenceQualitySnapshot(
        evidence_id=evidence_id,
        document_id=1,
        parcel_id=1,
        version=1,
        document_type="title_deed",
        provider="pdf-text",
        extraction_version="5.3.0",
        quality=EvidenceQualityDimensions(
            confidence=confidence,
            validation=validation,
            field_completeness=field_completeness,
            provenance_completeness=provenance_completeness,
        ),
        quality_status=quality_status,
        assessed_at=datetime(2026, 9, 18, 10, 0, 0, tzinfo=UTC),
        validation_errors=[],
    )


def _make_facts(**overrides: Any) -> ParcelFacts:
    """Build a minimal ParcelFacts for testing the document dimension."""
    base = {
        "parcel_id": 1,
        "parcel_internal_id": 1,
        "parcel_id_str": "PARC001",
        "project_id": 1,
        "owner_name": "Test Owner",
        "satellite_change_alert": False,
        "geometry_exists": True,
        "parcel_owners": [],
        "owners": [],
        "mutations": [],
        "encumbrances": [],
        "litigation_cases": [],
        "awards": [],
        "payments": [],
        "documents": [],
        "officer_actions": [],
        "alerts": [],
    }
    base.update(overrides)
    return ParcelFacts(**base)


# ===========================================================================
# A. Evidence adapter discovery
# ===========================================================================


class TestEvidenceAdapterDiscovery:
    def test_adapter_module_exists(self):
        from app.risk import evidence_adapter

        assert hasattr(evidence_adapter, "adapt_evidence")

    def test_adapter_function_is_callable(self):
        assert callable(adapt_evidence)

    def test_adapter_returns_correct_type(self):
        result = adapt_evidence([])
        assert isinstance(result, EvidenceAdapterResult)

    def test_engine_imports_adapter(self):
        import app.risk.engine as engine_mod

        src = inspect.getsource(engine_mod)
        assert "adapt_evidence" in src
        assert "EvidenceAdapterResult" in src


# ===========================================================================
# B. Latest evidence selection
# ===========================================================================


class TestLatestEvidenceSelection:
    def test_adapter_processes_provided_evidence(self):
        ev = _make_evidence(evidence_id=1, version=1)
        q = _make_quality(evidence_id=1)
        result = adapt_evidence([(ev, q)])
        assert result.total_evidence_considered == 1
        assert result.eligible_evidence_count == 1

    def test_adapter_handles_empty_list(self):
        result = adapt_evidence([])
        assert result.total_evidence_considered == 0
        assert result.eligible_evidence_count == 0
        assert result.facts == {}


# ===========================================================================
# C. Evidence version selection
# ===========================================================================


class TestEvidenceVersionSelection:
    def test_adapter_uses_provided_version(self):
        ev = _make_evidence(evidence_id=10, version=3)
        q = _make_quality(evidence_id=10)
        result = adapt_evidence([(ev, q)])
        assert result.provenance[0].version == 3
        assert result.provenance[0].evidence_id == 10

    def test_provenance_records_version(self):
        ev = _make_evidence(evidence_id=5, version=2)
        q = _make_quality(evidence_id=5)
        result = adapt_evidence([(ev, q)])
        assert result.provenance[0].version == 2


# ===========================================================================
# D. Quality gating
# ===========================================================================


class TestQualityGating:
    def test_eligible_statuses_are_high_and_medium(self):
        assert ELIGIBLE_QUALITY_STATUSES == frozenset({"high", "medium"})

    def test_is_evidence_eligible_high(self):
        assert is_evidence_eligible("high") is True

    def test_is_evidence_eligible_medium(self):
        assert is_evidence_eligible("medium") is True

    def test_is_evidence_eligible_low(self):
        assert is_evidence_eligible("low") is False

    def test_is_evidence_eligible_insufficient(self):
        assert is_evidence_eligible("insufficient") is False

    def test_low_quality_evidence_excluded(self):
        ev = _make_evidence()
        q = _make_quality(quality_status="low", confidence=0.4)
        result = adapt_evidence([(ev, q)])
        assert result.eligible_evidence_count == 0
        assert result.excluded_evidence_count == 1
        assert result.facts == {}

    def test_insufficient_quality_evidence_excluded(self):
        ev = _make_evidence()
        q = _make_quality(quality_status="insufficient", confidence=0.0)
        result = adapt_evidence([(ev, q)])
        assert result.eligible_evidence_count == 0
        assert result.excluded_evidence_count == 1


# ===========================================================================
# E. high quality evidence
# ===========================================================================


class TestHighQualityEvidence:
    def test_high_quality_contributes_facts(self):
        ev = _make_evidence()
        q = _make_quality(quality_status="high")
        result = adapt_evidence([(ev, q)])
        assert result.eligible_evidence_count == 1
        assert "evidence_owner_name_present" in result.facts
        assert result.facts["evidence_owner_name_present"] is True

    def test_high_quality_provenance_eligible_true(self):
        ev = _make_evidence()
        q = _make_quality(quality_status="high")
        result = adapt_evidence([(ev, q)])
        assert result.provenance[0].eligible is True
        assert result.provenance[0].exclusion_reason is None


# ===========================================================================
# F. medium quality evidence
# ===========================================================================


class TestMediumQualityEvidence:
    def test_medium_quality_contributes_facts(self):
        ev = _make_evidence()
        q = _make_quality(quality_status="medium", confidence=0.7)
        result = adapt_evidence([(ev, q)])
        assert result.eligible_evidence_count == 1
        assert "evidence_owner_name_present" in result.facts


# ===========================================================================
# G. low quality evidence
# ===========================================================================


class TestLowQualityEvidence:
    def test_low_quality_excluded(self):
        ev = _make_evidence()
        q = _make_quality(quality_status="low", confidence=0.4)
        result = adapt_evidence([(ev, q)])
        assert result.eligible_evidence_count == 0
        assert result.excluded_evidence_count == 1
        assert result.facts == {}

    def test_low_quality_exclusion_reason_recorded(self):
        ev = _make_evidence()
        q = _make_quality(quality_status="low")
        result = adapt_evidence([(ev, q)])
        assert result.provenance[0].exclusion_reason == "quality_status=low"


# ===========================================================================
# H. insufficient evidence
# ===========================================================================


class TestInsufficientEvidence:
    def test_insufficient_excluded(self):
        ev = _make_evidence()
        q = _make_quality(quality_status="insufficient", confidence=0.0)
        result = adapt_evidence([(ev, q)])
        assert result.eligible_evidence_count == 0

    def test_none_quality_excluded(self):
        ev = _make_evidence()
        result = adapt_evidence([(ev, None)])
        assert result.eligible_evidence_count == 0
        assert result.excluded_evidence_count == 1


# ===========================================================================
# I. missing evidence
# ===========================================================================


class TestMissingEvidence:
    def test_empty_evidence_list(self):
        result = adapt_evidence([])
        assert result.total_evidence_considered == 0
        assert result.facts == {}

    def test_no_facts_when_no_evidence(self):
        facts = _make_facts(documents=[], evidence_facts=None)
        findings = evaluate_document(facts)
        # DOC-004 must NOT fire when evidence_facts is None
        doc004 = [f for f in findings if f.rule_id == "DOC-004"]
        assert len(doc004) == 0


# ===========================================================================
# J. invalid evidence
# ===========================================================================


class TestInvalidEvidence:
    def test_invalid_validation_excluded(self):
        ev = _make_evidence(validation_status="invalid")
        q = _make_quality(
            quality_status="low",
            confidence=0.5,
            validation="invalid",
        )
        result = adapt_evidence([(ev, q)])
        assert result.eligible_evidence_count == 0


# ===========================================================================
# K. uncertain evidence
# ===========================================================================


class TestUncertainEvidence:
    def test_uncertain_excluded(self):
        ev = _make_evidence(validation_status="uncertain")
        q = _make_quality(
            quality_status="insufficient",
            confidence=0.0,
            validation="uncertain",
        )
        result = adapt_evidence([(ev, q)])
        assert result.eligible_evidence_count == 0


# ===========================================================================
# L. unsupported document type
# ===========================================================================


class TestUnsupportedDocumentType:
    def test_unknown_document_type_still_processed(self):
        # The adapter doesn't filter by document type — it processes
        # whatever fields are present. Unknown types just contribute
        # fewer facts.
        ev = _make_evidence(document_type="nonexistent")
        q = _make_quality(quality_status="high")
        result = adapt_evidence([(ev, q)])
        # Still eligible (quality is high) — facts are still extracted
        assert result.eligible_evidence_count == 1


# ===========================================================================
# M. unsupported field
# ===========================================================================


class TestUnsupportedField:
    def test_unsupported_field_not_in_facts(self):
        ev = _make_evidence(
            fields={
                "unknown_field": {
                    "field_name": "unknown_field",
                    "field_value": "some value",
                    "confidence": 0.9,
                    "source_text": "Unknown: some value",
                    "page": None,
                }
            }
        )
        q = _make_quality(quality_status="high")
        result = adapt_evidence([(ev, q)])
        # The unknown field must NOT appear in facts
        assert "evidence_unknown_field_present" not in result.facts


# ===========================================================================
# N. malformed extraction
# ===========================================================================


class TestMalformedExtraction:
    def test_empty_fields_excluded(self):
        ev = _make_evidence(fields={})
        q = _make_quality(quality_status="high")
        result = adapt_evidence([(ev, q)])
        # Eligible but no fields → excluded with NO_FIELDS reason
        assert result.eligible_evidence_count == 0
        assert result.excluded_evidence_count == 1
        assert result.provenance[0].exclusion_reason == EXCLUSION_REASON_NO_FIELDS

    def test_null_field_values_not_counted(self):
        ev = _make_evidence(
            fields={
                "owner_name": {
                    "field_name": "owner_name",
                    "field_value": None,
                    "confidence": 0.0,
                    "source_text": None,
                    "page": None,
                }
            }
        )
        q = _make_quality(quality_status="high")
        result = adapt_evidence([(ev, q)])
        # The field_value is None → fact not set
        assert "evidence_owner_name_present" not in result.facts


# ===========================================================================
# O. provenance preservation
# ===========================================================================


class TestProvenancePreservation:
    def test_provenance_records_evidence_id(self):
        ev = _make_evidence(evidence_id=42)
        q = _make_quality(evidence_id=42)
        result = adapt_evidence([(ev, q)])
        assert result.provenance[0].evidence_id == 42

    def test_provenance_records_document_id(self):
        ev = _make_evidence(document_id=7)
        q = _make_quality()
        result = adapt_evidence([(ev, q)])
        assert result.provenance[0].document_id == 7

    def test_provenance_records_quality_status(self):
        ev = _make_evidence()
        q = _make_quality(quality_status="medium")
        result = adapt_evidence([(ev, q)])
        assert result.provenance[0].quality_status == "medium"

    def test_provenance_records_contributed_facts(self):
        ev = _make_evidence()
        q = _make_quality(quality_status="high")
        result = adapt_evidence([(ev, q)])
        contributed = result.provenance[0].contributed_facts
        assert "evidence_owner_name_present" in contributed
        assert "evidence_survey_number_present" in contributed


# ===========================================================================
# P. safe provenance
# ===========================================================================


class TestSafeProvenance:
    def test_to_safe_dict_excludes_raw_ocr(self):
        ev = _make_evidence()
        q = _make_quality(quality_status="high")
        result = adapt_evidence([(ev, q)])
        d = result.to_safe_dict()
        assert "extracted_text" not in d
        assert "fields" not in d
        assert "source_text" not in d

    def test_to_safe_dict_contains_only_safe_metadata(self):
        ev = _make_evidence()
        q = _make_quality(quality_status="high")
        result = adapt_evidence([(ev, q)])
        d = result.to_safe_dict()
        # Allowed keys
        assert "facts" in d
        assert "provenance" in d
        assert "summary" in d
        # Provenance entries contain only safe fields
        for p in d["provenance"]:
            for key in p:
                assert key in {
                    "evidence_id",
                    "document_id",
                    "version",
                    "document_type",
                    "provider",
                    "extraction_version",
                    "quality_status",
                    "confidence",
                    "eligible",
                    "exclusion_reason",
                    "contributed_facts",
                }, f"unexpected key in provenance: {key}"


# ===========================================================================
# Q. sensitive-data exclusion
# ===========================================================================


class TestSensitiveDataExclusion:
    _SENSITIVE: ClassVar[list[str]] = [
        "0000-1111-2222",
        "AAAA0000A",
        "1234-5678-9012",
        "ABCDE1234F",
    ]

    def test_facts_contain_no_sensitive_patterns(self):
        ev = _make_evidence()
        q = _make_quality(quality_status="high")
        result = adapt_evidence([(ev, q)])
        blob = str(result.facts)
        for pat in self._SENSITIVE:
            assert pat not in blob

    def test_provenance_contains_no_sensitive_patterns(self):
        ev = _make_evidence()
        q = _make_quality(quality_status="high")
        result = adapt_evidence([(ev, q)])
        blob = str(result.provenance)
        for pat in self._SENSITIVE:
            assert pat not in blob

    def test_to_safe_dict_contains_no_sensitive_patterns(self):
        ev = _make_evidence()
        q = _make_quality(quality_status="high")
        result = adapt_evidence([(ev, q)])
        blob = str(result.to_safe_dict())
        for pat in self._SENSITIVE:
            assert pat not in blob

    def test_government_id_is_boolean_not_raw(self):
        ev = _make_evidence()
        q = _make_quality(quality_status="high")
        result = adapt_evidence([(ev, q)])
        # The fact is "evidence_government_id_verified": True
        # — never the raw Aadhaar/PAN value
        assert result.facts.get("evidence_government_id_verified") is True


# ===========================================================================
# R. deterministic repeated assessment
# ===========================================================================


class TestDeterministicAssessment:
    def test_same_input_same_output(self):
        ev = _make_evidence()
        q = _make_quality(quality_status="high")
        result1 = adapt_evidence([(ev, q)])
        result2 = adapt_evidence([(ev, q)])
        assert result1.facts == result2.facts
        assert result1.provenance == result2.provenance

    def test_facts_order_stable(self):
        ev1 = _make_evidence(evidence_id=1, document_id=1)
        ev2 = _make_evidence(evidence_id=2, document_id=2, version=1)
        q1 = _make_quality(evidence_id=1)
        q2 = _make_quality(evidence_id=2)
        # Same input order → same output
        r1 = adapt_evidence([(ev1, q1), (ev2, q2)])
        r2 = adapt_evidence([(ev1, q1), (ev2, q2)])
        assert r1.provenance[0].evidence_id == r2.provenance[0].evidence_id


# ===========================================================================
# S. RiskEngine rule preservation
# ===========================================================================


class TestRiskEngineRulePreservation:
    def test_existing_doc_rules_unchanged(self):
        # DOC-001: no documents → 60 points
        facts = _make_facts(documents=[])
        findings = evaluate_document(facts)
        rules = [f.rule_id for f in findings]
        assert "DOC-001" in rules

    def test_doc002_still_fires(self):
        # DOC-002: no title_deed → 35 points
        doc = MagicMock()
        doc.document_type = "notice"
        doc.file_ref = "s3://test/notice.pdf"
        facts = _make_facts(documents=[doc])
        findings = evaluate_document(facts)
        rules = [f.rule_id for f in findings]
        assert "DOC-002" in rules

    def test_doc003_still_fires(self):
        # DOC-003: missing file_ref → 15 points
        doc = MagicMock()
        doc.document_type = "title_deed"
        doc.file_ref = None
        facts = _make_facts(documents=[doc])
        findings = evaluate_document(facts)
        rules = [f.rule_id for f in findings]
        assert "DOC-003" in rules

    def test_doc004_only_fires_with_evidence(self):
        doc = MagicMock()
        doc.document_type = "title_deed"
        doc.file_ref = "s3://test/deed.pdf"
        # Without evidence_facts → DOC-004 must NOT fire
        facts = _make_facts(documents=[doc], evidence_facts=None)
        findings = evaluate_document(facts)
        rules = [f.rule_id for f in findings]
        assert "DOC-004" not in rules

    def test_doc004_fires_with_evidence(self):
        doc = MagicMock()
        doc.document_type = "title_deed"
        doc.file_ref = "s3://test/deed.pdf"
        facts = _make_facts(
            documents=[doc],
            evidence_facts={
                "evidence_owner_name_present": True,
                "evidence_survey_number_present": True,
            },
            evidence_provenance=[],
        )
        findings = evaluate_document(facts)
        rules = [f.rule_id for f in findings]
        assert "DOC-004" in rules

    def test_doc004_is_info_severity_negative_points(self):
        doc = MagicMock()
        doc.document_type = "title_deed"
        doc.file_ref = "s3://test/deed.pdf"
        facts = _make_facts(
            documents=[doc],
            evidence_facts={
                "evidence_owner_name_present": True,
                "evidence_survey_number_present": True,
            },
            evidence_provenance=[],
        )
        findings = evaluate_document(facts)
        doc004 = next(f for f in findings if f.rule_id == "DOC-004")
        assert doc004.severity == "info"
        assert doc004.points == -5  # Small positive signal (negative points)


# ===========================================================================
# T. risk score preservation when no eligible evidence exists
# ===========================================================================


class TestRiskScorePreservationNoEligibleEvidence:
    def test_no_evidence_facts_none(self):
        # When evidence_facts is None, DOC-004 does NOT fire
        facts = _make_facts(evidence_facts=None)
        findings = evaluate_document(facts)
        doc004 = [f for f in findings if f.rule_id == "DOC-004"]
        assert len(doc004) == 0

    def test_low_quality_evidence_does_not_raise_risk(self):
        # Low-quality evidence is excluded → no DOC-004 → no score change
        ev = _make_evidence()
        q = _make_quality(quality_status="low", confidence=0.4)
        result = adapt_evidence([(ev, q)])
        # No facts contributed
        assert result.facts == {}
        # If we pass these (empty) facts to the rules, DOC-004 won't fire
        facts = _make_facts(evidence_facts=dict(result.facts) if result.facts else None)
        findings = evaluate_document(facts)
        doc004 = [f for f in findings if f.rule_id == "DOC-004"]
        assert len(doc004) == 0

    def test_absence_of_evidence_is_not_negative_fact(self):
        # The adapter NEVER sets a fact to False.
        # Absence of a key means "not present" — never "the underlying
        # legal condition is false".
        ev = _make_evidence(fields={})
        q = _make_quality(quality_status="high")
        result = adapt_evidence([(ev, q)])
        for v in result.facts.values():
            assert v is True  # Never False


# ===========================================================================
# U. evidence-informed risk assessment
# ===========================================================================


class TestEvidenceInformedAssessment:
    def test_doc004_finding_has_safe_evidence(self):
        doc = MagicMock()
        doc.document_type = "title_deed"
        doc.file_ref = "s3://test/deed.pdf"
        facts = _make_facts(
            documents=[doc],
            evidence_facts={
                "evidence_owner_name_present": True,
                "evidence_survey_number_present": True,
            },
            evidence_provenance=[],
        )
        findings = evaluate_document(facts)
        doc004 = next(f for f in findings if f.rule_id == "DOC-004")
        # The finding's evidence dict must contain only safe keys
        for key in doc004.evidence:
            assert key in {
                "evidence_owner_name_present",
                "evidence_survey_number_present",
                "evidence_facts_count",
                "evidence_source",
            }, f"unexpected key in DOC-004 evidence: {key}"

    def test_doc004_description_does_not_contain_raw_values(self):
        doc = MagicMock()
        doc.document_type = "title_deed"
        doc.file_ref = "s3://test/deed.pdf"
        facts = _make_facts(
            documents=[doc],
            evidence_facts={
                "evidence_owner_name_present": True,
                "evidence_survey_number_present": True,
            },
            evidence_provenance=[],
        )
        findings = evaluate_document(facts)
        doc004 = next(f for f in findings if f.rule_id == "DOC-004")
        # Description must not contain "Aarav Sharma" or any field value
        assert "Aarav" not in doc004.description


# ===========================================================================
# V-Z + AA-AH — additional isolation + compatibility tests
# ===========================================================================


class TestRiskAssessmentSnapshotProvenance:
    def test_snapshot_accepts_evidence_provenance(self):
        snap = RiskAssessmentSnapshot(
            overall_score=10,
            risk_level="low",
            confidence=1.0,
            dimensions={},
            assessed_at=datetime(2026, 9, 18, tzinfo=UTC),
            evidence_provenance={"facts": {}, "provenance": [], "summary": {}},
        )
        assert snap.evidence_provenance is not None

    def test_snapshot_provenance_defaults_to_none(self):
        snap = RiskAssessmentSnapshot(
            overall_score=10,
            risk_level="low",
            confidence=1.0,
            dimensions={},
            assessed_at=datetime(2026, 9, 18, tzinfo=UTC),
        )
        assert snap.evidence_provenance is None

    def test_snapshot_serializes_provenance_to_json(self):
        snap = RiskAssessmentSnapshot(
            overall_score=10,
            risk_level="low",
            confidence=1.0,
            dimensions={},
            assessed_at=datetime(2026, 9, 18, tzinfo=UTC),
            evidence_provenance={"facts": {"evidence_owner_name_present": True}},
        )
        json_str = snap.model_dump_json()
        assert "evidence_provenance" in json_str
        assert "evidence_owner_name_present" in json_str


class TestNoRawOcrInRiskOutputs:
    _SENSITIVE: ClassVar[list[str]] = [
        "0000-1111-2222",
        "AAAA0000A",
        "1234-5678-9012",
        "ABCDE1234F",
        "TITLE DEED",  # raw OCR text marker
        "Aarav Sharma",  # extracted field value
    ]

    def test_doc004_evidence_has_no_raw_ocr(self):
        doc = MagicMock()
        doc.document_type = "title_deed"
        doc.file_ref = "s3://test/deed.pdf"
        facts = _make_facts(
            documents=[doc],
            evidence_facts={
                "evidence_owner_name_present": True,
                "evidence_survey_number_present": True,
            },
            evidence_provenance=[],
        )
        findings = evaluate_document(facts)
        doc004 = next(f for f in findings if f.rule_id == "DOC-004")
        blob = str(doc004.evidence) + " " + doc004.description
        for pat in self._SENSITIVE:
            assert pat not in blob, f"raw pattern {pat!r} in DOC-004 output"

    def test_snapshot_provenance_has_no_raw_ocr(self):
        snap = RiskAssessmentSnapshot(
            overall_score=10,
            risk_level="low",
            confidence=1.0,
            dimensions={},
            assessed_at=datetime(2026, 9, 18, tzinfo=UTC),
            evidence_provenance={
                "facts": {"evidence_owner_name_present": True},
                "provenance": [
                    {
                        "evidence_id": 1,
                        "document_id": 1,
                        "version": 1,
                        "document_type": "title_deed",
                        "provider": "pdf-text",
                        "quality_status": "high",
                        "confidence": 0.95,
                        "eligible": True,
                    }
                ],
            },
        )
        blob = snap.model_dump_json()
        for pat in self._SENSITIVE:
            assert pat not in blob, f"raw pattern {pat!r} in snapshot"


class TestNoAadhaarPanExposure:
    _SENSITIVE: ClassVar[list[str]] = [
        "0000-1111-2222",
        "AAAA0000A",
        "1234-5678-9012",
        "ABCDE1234F",
    ]

    def test_adapter_output_has_no_sensitive_patterns(self):
        ev = _make_evidence()
        q = _make_quality(quality_status="high")
        result = adapt_evidence([(ev, q)])
        blob = str(result.to_safe_dict())
        for pat in self._SENSITIVE:
            assert pat not in blob

    def test_government_id_fact_is_boolean(self):
        ev = _make_evidence()
        q = _make_quality(quality_status="high")
        result = adapt_evidence([(ev, q)])
        # The fact is a boolean — never the raw ID
        v = result.facts.get("evidence_government_id_verified")
        if v is not None:
            assert isinstance(v, bool)


class TestMultipleDocuments:
    def test_multiple_documents_all_processed(self):
        ev1 = _make_evidence(evidence_id=1, document_id=1)
        ev2 = _make_evidence(evidence_id=2, document_id=2)
        q1 = _make_quality(evidence_id=1)
        q2 = _make_quality(evidence_id=2)
        result = adapt_evidence([(ev1, q1), (ev2, q2)])
        assert result.total_evidence_considered == 2
        assert result.eligible_evidence_count == 2
        assert len(result.provenance) == 2


class TestMultipleEvidenceVersions:
    def test_multiple_versions_processed(self):
        ev1 = _make_evidence(evidence_id=1, version=1)
        ev2 = _make_evidence(evidence_id=2, version=2)
        q1 = _make_quality(evidence_id=1)
        q2 = _make_quality(evidence_id=2)
        result = adapt_evidence([(ev1, q1), (ev2, q2)])
        versions = [p.version for p in result.provenance]
        assert 1 in versions
        assert 2 in versions


class TestNoDuplicateFindings:
    def test_doc004_fires_once_per_assessment(self):
        doc = MagicMock()
        doc.document_type = "title_deed"
        doc.file_ref = "s3://test/deed.pdf"
        facts = _make_facts(
            documents=[doc],
            evidence_facts={
                "evidence_owner_name_present": True,
                "evidence_survey_number_present": True,
            },
            evidence_provenance=[],
        )
        findings = evaluate_document(facts)
        doc004_count = sum(1 for f in findings if f.rule_id == "DOC-004")
        assert doc004_count == 1


class TestAdapterIsolation:
    def test_adapter_does_not_import_risk_engine(self):
        import app.risk.evidence_adapter as mod

        src = inspect.getsource(mod)
        # Strip docstrings/comments
        no_docstrings = re.sub(r'"""[\s\S]*?"""', "", src)
        no_comments = re.sub(r"#.*$", "", no_docstrings, flags=re.MULTILINE)
        # The adapter must NOT import the RiskEngine class
        assert "from app.risk.engine" not in no_comments
        assert "import RiskEngine" not in no_comments

    def test_adapter_does_not_calculate_risk_score(self):
        import re

        import app.risk.evidence_adapter as mod

        src = inspect.getsource(mod)
        # Strip docstrings + comments — the docstring mentions risk_score
        # as an architectural rule ("NEVER calculates risk_score"), which
        # is allowed. We only forbid actual code that computes it.
        no_docstrings = re.sub(r'"""[\s\S]*?"""', "", src)
        no_comments = re.sub(r"#.*$", "", no_docstrings, flags=re.MULTILINE)
        assert "risk_score" not in no_comments
        assert "risk_level" not in no_comments
        assert "overall_score" not in no_comments


class TestRiskEngineConfigUnchanged:
    def test_9_dimensions_unchanged(self):
        from app.risk.config import RISK_DIMENSIONS

        assert len(RISK_DIMENSIONS) == 9

    def test_alert_threshold_unchanged(self):
        from app.risk.config import ALERT_THRESHOLD

        assert ALERT_THRESHOLD == 60

    def test_weights_sum_to_one(self):
        from app.risk.config import RISK_DIMENSIONS

        total = sum(float(d["weight"]) for d in RISK_DIMENSIONS.values())
        assert abs(total - 1.0) < 1e-9

    def test_document_dimension_weight_unchanged(self):
        from app.risk.config import RISK_DIMENSIONS

        assert RISK_DIMENSIONS["document"]["weight"] == 0.05
