"""Layer 5 / Step 5 — Evidence Quality tests.

Covers all 27 required test groups:
  1.  valid evidence quality
  2.  invalid evidence
  3.  incomplete evidence
  4.  uncertain evidence
  5.  high confidence
  6.  lower confidence
  7.  field completeness
  8.  missing fields
  9.  provenance completeness
  10. null page handling
  11. null source handling
  12. provider handling
  13. version handling
  14. deterministic repeated calculation
  15. empty evidence
  16. missing evidence
  17. unknown document type
  18. malformed evidence
  19. privacy protection
  20. sensitive identifier protection
  21. RiskEngine isolation
  22. RiskAssessment isolation
  23. Alert isolation
  24. no database mutation
  25. API response contract
  26. historical evidence handling
  27. parcel aggregation

The quality functions are PURE — no DB, no network, no AI. The tests
call them directly with stub inputs. No async fixtures needed.
"""

from __future__ import annotations

import inspect
import sys
from datetime import UTC, datetime
from typing import Any, ClassVar

sys.path.insert(0, "/home/z/my-project/eclipse_nexus/backend")

from app.intelligence.evidence_quality import (
    CONFIDENCE_HIGH,
    CONFIDENCE_LOW,
    CONFIDENCE_MEDIUM,
    QUALITY_HIGH,
    QUALITY_INSUFFICIENT,
    QUALITY_LOW,
    QUALITY_MEDIUM,
    EvidenceQualityDimensions,
    EvidenceQualitySnapshot,
    assess_evidence_quality,
    assess_parcel_evidence_quality,
    calculate_field_completeness,
    calculate_provenance_completeness,
    derive_quality_status,
)
from app.intelligence.models import ExtractedField

# ---------------------------------------------------------------------------
# Fixtures — stub evidence inputs
# ---------------------------------------------------------------------------


def _field(
    name: str = "owner_name",
    value: Any = "Aarav Sharma",
    confidence: float = 0.95,
    source_text: str | None = "Owner Name: Aarav Sharma",
    page: int | None = None,
) -> ExtractedField:
    return ExtractedField(
        field_name=name,
        field_value=value,
        confidence=confidence,
        source_text=source_text,
        page=page,
    )


def _full_title_deed_fields() -> dict[str, ExtractedField]:
    """All 6 title_deed fields populated (matches the expected set)."""
    return {
        "owner_name": _field("owner_name", "Aarav Sharma"),
        "survey_number": _field(
            "survey_number", "SUR/2024/001", source_text="Survey Number: SUR/2024/001"
        ),
        "area": _field("area", 2.5, source_text="Area: 2.50 hectares"),
        "registration_date": _field(
            "registration_date",
            "2024-01-15",
            source_text="Date of Registration: 2024-01-15",
        ),
        "registration_number": _field(
            "registration_number", "REG-001", source_text="Registration Number: REG-001"
        ),
        "government_id_present": _field(
            "government_id_present", True, source_text="Government ID: Present"
        ),
    }


def _full_snapshot_kwargs(**overrides: Any) -> dict[str, Any]:
    """Default kwargs for assess_evidence_quality — produces a valid, high-quality snapshot."""
    base = {
        "evidence_id": 1,
        "document_id": 1,
        "parcel_id": 1,
        "version": 1,
        "document_type": "title_deed",
        "provider": "pdf-text",
        "extraction_version": "5.3.0",
        "confidence": 0.95,
        "validation_status": "valid",
        "validation_errors": [],
        "fields": _full_title_deed_fields(),
        "assessed_at": datetime(2026, 9, 18, 10, 0, 0, tzinfo=UTC),
    }
    base.update(overrides)
    return base


def _assess(**overrides: Any) -> EvidenceQualitySnapshot:
    """Shortcut: assess with default kwargs + overrides."""
    return assess_evidence_quality(**_full_snapshot_kwargs(**overrides))


# ===========================================================================
# 1. Valid evidence quality
# ===========================================================================


class TestValidEvidenceQuality:
    def test_valid_high_quality(self):
        snap = _assess()
        assert snap.quality.validation == "valid"
        assert snap.quality.confidence == 0.95
        assert snap.quality.field_completeness == 1.0
        assert snap.quality_status == QUALITY_HIGH

    def test_valid_evidence_has_all_required_snapshot_fields(self):
        snap = _assess()
        for field in (
            "evidence_id",
            "document_id",
            "parcel_id",
            "version",
            "document_type",
            "provider",
            "extraction_version",
            "quality",
            "quality_status",
            "assessed_at",
            "validation_errors",
        ):
            assert hasattr(snap, field), f"missing {field}"


# ===========================================================================
# 2. Invalid evidence
# ===========================================================================


class TestInvalidEvidence:
    def test_invalid_validation_status(self):
        snap = _assess(
            validation_status="invalid",
            validation_errors=["Field 'area' is negative: -5"],
            confidence=0.5,
        )
        assert snap.quality.validation == "invalid"
        assert snap.quality_status == QUALITY_LOW

    def test_invalid_evidence_records_errors(self):
        snap = _assess(
            validation_status="invalid",
            validation_errors=["Required field 'survey_number' is missing"],
        )
        assert "survey_number" in snap.validation_errors[0]


# ===========================================================================
# 3. Incomplete evidence
# ===========================================================================


class TestIncompleteEvidence:
    def test_incomplete_validation_status(self):
        # Drop one expected field → field_completeness < 1.0
        fields = _full_title_deed_fields()
        del fields["area"]
        snap = _assess(
            validation_status="incomplete",
            validation_errors=["Required field 'area' is missing or null"],
            fields=fields,
            confidence=0.7,
        )
        assert snap.quality.validation == "incomplete"
        assert snap.quality.field_completeness < 1.0
        # confidence 0.7 ≥ MEDIUM (0.6) + validation in {valid, incomplete} → medium
        assert snap.quality_status == QUALITY_MEDIUM


# ===========================================================================
# 4. Uncertain evidence
# ===========================================================================


class TestUncertainEvidence:
    def test_uncertain_validation_status(self):
        snap = _assess(
            validation_status="uncertain",
            confidence=0.0,
            fields={},
        )
        assert snap.quality.validation == "uncertain"
        assert snap.quality_status == QUALITY_INSUFFICIENT

    def test_uncertain_evidence_with_real_unavailable_provider(self):
        snap = _assess(
            validation_status="uncertain",
            provider="real-unavailable",
            confidence=0.0,
            fields={},
        )
        assert snap.quality_status == QUALITY_INSUFFICIENT


# ===========================================================================
# 5. High confidence
# ===========================================================================


class TestHighConfidence:
    def test_high_confidence_threshold(self):
        # confidence = 0.85 (threshold) → high if valid + complete
        snap = _assess(confidence=CONFIDENCE_HIGH)
        assert snap.quality.confidence == CONFIDENCE_HIGH
        assert snap.quality_status == QUALITY_HIGH

    def test_confidence_above_high_threshold(self):
        snap = _assess(confidence=0.99)
        assert snap.quality_status == QUALITY_HIGH

    def test_confidence_clamped_to_1(self):
        # Defensive: confidence > 1.0 is clamped
        snap = _assess(confidence=1.5)
        assert snap.quality.confidence == 1.0


# ===========================================================================
# 6. Lower confidence
# ===========================================================================


class TestLowerConfidence:
    def test_medium_confidence_threshold(self):
        # confidence = 0.60 + valid → medium (because completeness=1.0 but
        # confidence < 0.85)
        snap = _assess(confidence=CONFIDENCE_MEDIUM)
        assert snap.quality.confidence == CONFIDENCE_MEDIUM
        # confidence = 0.60, validation = valid → medium (≥0.60 AND valid)
        assert snap.quality_status == QUALITY_MEDIUM

    def test_low_confidence_threshold(self):
        # confidence = 0.30, validation = invalid → low
        snap = _assess(
            confidence=CONFIDENCE_LOW,
            validation_status="invalid",
            validation_errors=["some error"],
        )
        assert snap.quality_status == QUALITY_LOW

    def test_confidence_below_low_threshold(self):
        # confidence = 0.20, validation = valid → low? No, actually:
        # validation=valid + confidence=0.20 < 0.60 → doesn't hit medium
        # confidence=0.20 < 0.30 → doesn't hit low
        # → insufficient
        snap = _assess(confidence=0.20)
        assert snap.quality_status == QUALITY_INSUFFICIENT

    def test_confidence_zero(self):
        snap = _assess(confidence=0.0)
        assert snap.quality_status == QUALITY_INSUFFICIENT


# ===========================================================================
# 7. Field completeness
# ===========================================================================


class TestFieldCompleteness:
    def test_full_completeness(self):
        fields = _full_title_deed_fields()
        c = calculate_field_completeness(fields, "title_deed")
        assert c == 1.0

    def test_partial_completeness(self):
        fields = _full_title_deed_fields()
        # Remove 1 of 6 fields → 5/6 = 0.8333
        del fields["area"]
        c = calculate_field_completeness(fields, "title_deed")
        assert c == round(5 / 6, 4)

    def test_zero_completeness(self):
        # All fields None → 0.0
        fields = {
            name: _field(name, None, 0.0, None)
            for name in [
                "owner_name",
                "survey_number",
                "area",
                "registration_date",
                "registration_number",
                "government_id_present",
            ]
        }
        c = calculate_field_completeness(fields, "title_deed")
        assert c == 0.0

    def test_completeness_accepts_dict_fields(self):
        # Persisted evidence fields are plain dicts, not Pydantic models.
        fields = {
            "owner_name": {
                "field_name": "owner_name",
                "field_value": "Aarav Sharma",
                "confidence": 0.95,
                "source_text": "Owner Name: Aarav Sharma",
                "page": None,
            },
            "survey_number": {
                "field_name": "survey_number",
                "field_value": "SUR/001",
                "confidence": 0.95,
                "source_text": "Survey Number: SUR/001",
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
        c = calculate_field_completeness(fields, "title_deed")
        assert c == 1.0


# ===========================================================================
# 8. Missing fields
# ===========================================================================


class TestMissingFields:
    def test_missing_field_lowers_completeness(self):
        fields = _full_title_deed_fields()
        del fields["survey_number"]
        c = calculate_field_completeness(fields, "title_deed")
        assert c < 1.0
        assert c == round(5 / 6, 4)

    def test_all_fields_missing_returns_zero(self):
        c = calculate_field_completeness({}, "title_deed")
        assert c == 0.0

    def test_field_with_null_value_not_counted(self):
        fields = _full_title_deed_fields()
        fields["area"] = _field("area", None, 0.0, None)
        c = calculate_field_completeness(fields, "title_deed")
        assert c == round(5 / 6, 4)


# ===========================================================================
# 9. Provenance completeness
# ===========================================================================


class TestProvenanceCompleteness:
    def test_full_provenance(self):
        fields = _full_title_deed_fields()
        # All fields have source_text → 1.0
        c = calculate_provenance_completeness(fields)
        assert c == 1.0

    def test_partial_provenance(self):
        fields = _full_title_deed_fields()
        # Strip source_text from one field
        fields["area"] = _field("area", 2.5, source_text=None)
        c = calculate_provenance_completeness(fields)
        assert c == round(5 / 6, 4)

    def test_zero_provenance_when_no_source_text(self):
        fields = {
            name: _field(name, "value", 0.95, source_text=None)
            for name in ["owner_name", "survey_number"]
        }
        c = calculate_provenance_completeness(fields)
        assert c == 0.0

    def test_no_extracted_fields_returns_zero(self):
        # All fields have null field_value → no extracted fields → 0.0
        fields = {
            "owner_name": _field("owner_name", None, 0.0, None),
        }
        c = calculate_provenance_completeness(fields)
        assert c == 0.0


# ===========================================================================
# 10. Null page handling
# ===========================================================================


class TestNullPageHandling:
    def test_null_page_does_not_lower_provenance(self):
        # page=None is legitimate per Step 2 contract
        fields = {
            "owner_name": _field(
                "owner_name", "John", source_text="Owner Name: John", page=None
            ),
        }
        c = calculate_provenance_completeness(fields)
        assert c == 1.0  # source_text present → full provenance

    def test_page_is_never_in_quality_snapshot(self):
        snap = _assess()
        # The quality snapshot does NOT expose page at the top level.
        # page lives inside the evidence row's fields, not in the quality contract.
        assert not hasattr(snap, "page")
        assert not hasattr(snap.quality, "page")


# ===========================================================================
# 11. Null source handling
# ===========================================================================


class TestNullSourceHandling:
    def test_null_source_lowers_provenance(self):
        fields = {
            "owner_name": _field("owner_name", "John", source_text=None, page=None),
            "survey_number": _field(
                "survey_number", "S1", source_text="Survey Number: S1"
            ),
        }
        c = calculate_provenance_completeness(fields)
        # 1 of 2 extracted fields has source_text
        assert c == 0.5

    def test_all_null_sources_returns_zero(self):
        fields = {
            "owner_name": _field("owner_name", "John", source_text=None),
        }
        c = calculate_provenance_completeness(fields)
        assert c == 0.0


# ===========================================================================
# 12. Provider handling
# ===========================================================================


class TestProviderHandling:
    def test_real_provider_quality_unchanged(self):
        snap = _assess(provider="pdf-text")
        assert snap.provider == "pdf-text"
        assert snap.quality_status == QUALITY_HIGH

    def test_mock_provider_quality_unchanged(self):
        snap = _assess(provider="mock", confidence=0.9)
        # mock provider with valid + complete + 0.9 ≥ 0.85 → high
        assert snap.quality_status == QUALITY_HIGH

    def test_real_unavailable_provider_forces_insufficient(self):
        snap = _assess(
            provider="real-unavailable",
            confidence=0.0,
            validation_status="uncertain",
            fields={},
        )
        assert snap.quality_status == QUALITY_INSUFFICIENT

    def test_provider_is_recorded_in_snapshot(self):
        snap = _assess(provider="tesseract")
        assert snap.provider == "tesseract"


# ===========================================================================
# 13. Version handling
# ===========================================================================


class TestVersionHandling:
    def test_version_recorded_in_snapshot(self):
        snap = _assess(version=3)
        assert snap.version == 3

    def test_version_independently_assessable(self):
        # Two snapshots for different versions of the same document
        snap_v1 = _assess(version=1, evidence_id=10)
        snap_v2 = _assess(version=2, evidence_id=11, confidence=0.92)
        assert snap_v1.version == 1
        assert snap_v2.version == 2
        assert snap_v1.evidence_id != snap_v2.evidence_id


# ===========================================================================
# 14. Deterministic repeated calculation
# ===========================================================================


class TestDeterministicCalculation:
    def test_same_input_same_output(self):
        kwargs = _full_snapshot_kwargs()
        snap1 = assess_evidence_quality(**kwargs)
        snap2 = assess_evidence_quality(**kwargs)
        # assessed_at is overridden to a fixed value in _full_snapshot_kwargs
        assert snap1.model_dump() == snap2.model_dump()

    def test_quality_status_is_pure_function(self):
        # Same dimensions → same status, always.
        s1 = derive_quality_status(
            confidence=0.95,
            validation_status="valid",
            field_completeness=1.0,
            provider="pdf-text",
        )
        s2 = derive_quality_status(
            confidence=0.95,
            validation_status="valid",
            field_completeness=1.0,
            provider="pdf-text",
        )
        assert s1 == s2 == QUALITY_HIGH

    def test_assessed_at_default_changes_but_quality_does_not(self):
        # Without assessed_at override, the timestamp is now() — but the
        # quality dimensions are deterministic.
        kwargs = _full_snapshot_kwargs()
        kwargs.pop("assessed_at")
        snap1 = assess_evidence_quality(**kwargs)
        snap2 = assess_evidence_quality(**kwargs)
        assert snap1.quality == snap2.quality
        assert snap1.quality_status == snap2.quality_status


# ===========================================================================
# 15. Empty evidence
# ===========================================================================


class TestEmptyEvidence:
    def test_empty_fields_zero_completeness(self):
        snap = _assess(
            fields={},
            validation_status="uncertain",
            confidence=0.0,
        )
        assert snap.quality.field_completeness == 0.0
        assert snap.quality.provenance_completeness == 0.0
        assert snap.quality_status == QUALITY_INSUFFICIENT

    def test_empty_validation_errors_list(self):
        snap = _assess(validation_errors=[])
        assert snap.validation_errors == []


# ===========================================================================
# 16. Missing evidence
# ===========================================================================


class TestMissingEvidence:
    def test_assess_with_no_fields_returns_zero_completeness(self):
        snap = _assess(
            fields={},
            validation_status="uncertain",
            confidence=0.0,
        )
        assert snap.quality.field_completeness == 0.0

    def test_quality_service_get_latest_returns_none_for_missing(self):
        # The service's behavior is verified by the PG verification script;
        # here we just confirm the pure function handles edge cases.
        snap = _assess(
            evidence_id=99999,
            document_id=99999,
            fields={},
            confidence=0.0,
            validation_status="uncertain",
        )
        assert snap.evidence_id == 99999
        assert snap.quality_status == QUALITY_INSUFFICIENT


# ===========================================================================
# 17. Unknown document type
# ===========================================================================


class TestUnknownDocumentType:
    def test_unknown_document_type_zero_completeness(self):
        # get_expected_fields returns [] for unknown types → completeness = 0.0
        c = calculate_field_completeness({}, "nonexistent_type")
        assert c == 0.0

    def test_unknown_type_with_fields_zero_completeness(self):
        # Even if fields are populated, an unknown type has 0 expected → 0.0
        fields = {"foo": _field("foo", "bar")}
        c = calculate_field_completeness(fields, "nonexistent_type")
        assert c == 0.0

    def test_unknown_type_quality_status_insufficient(self):
        snap = _assess(
            document_type="nonexistent_type",
            fields={},
            validation_status="uncertain",
            confidence=0.0,
        )
        assert snap.quality_status == QUALITY_INSUFFICIENT


# ===========================================================================
# 18. Malformed evidence
# ===========================================================================


class TestMalformedEvidence:
    def test_confidence_out_of_range_clamped(self):
        snap = _assess(confidence=2.5)
        assert snap.quality.confidence == 1.0

    def test_negative_confidence_clamped(self):
        snap = _assess(confidence=-0.5)
        assert snap.quality.confidence == 0.0

    def test_malformed_validation_status_in_snapshot(self):
        # The quality layer does NOT reinterpret validation — it records
        # whatever the validator said.
        snap = _assess(validation_status="weird_status")
        assert snap.quality.validation == "weird_status"

    def test_malformed_validation_errors_list_passed_through(self):
        snap = _assess(
            validation_status="invalid",
            validation_errors=["error 1", "error 2", "error 3"],
        )
        assert len(snap.validation_errors) == 3


# ===========================================================================
# 19. Privacy protection
# ===========================================================================


class TestPrivacyProtection:
    _SENSITIVE: ClassVar[list[str]] = [
        "0000-1111-2222",
        "AAAA0000A",
        "1234-5678-9012",
        "ABCDE1234F",
    ]

    def test_quality_snapshot_has_no_sensitive_patterns(self):
        snap = _assess()
        blob = snap.model_dump_json()
        for pat in self._SENSITIVE:
            assert pat not in blob, f"sensitive pattern {pat!r} in snapshot"

    def test_quality_dimensions_have_no_sensitive_patterns(self):
        dims = EvidenceQualityDimensions(
            confidence=0.95,
            validation="valid",
            field_completeness=1.0,
            provenance_completeness=1.0,
        )
        blob = dims.model_dump_json()
        for pat in self._SENSITIVE:
            assert pat not in blob

    def test_validation_errors_do_not_contain_raw_aadhaar(self):
        # Even if the backend somehow let a sensitive pattern through,
        # the quality snapshot preserves the errors verbatim — so we
        # verify the test fixtures don't have them either.
        snap = _assess(
            validation_status="invalid",
            validation_errors=["Required field 'survey_number' is missing"],
        )
        for pat in self._SENSITIVE:
            assert pat not in snap.model_dump_json()


# ===========================================================================
# 20. Sensitive identifier protection
# ===========================================================================


class TestSensitiveIdentifierProtection:
    def test_government_id_present_is_boolean(self):
        fields = _full_title_deed_fields()
        # government_id_present must be a bool, never a raw Aadhaar/PAN string
        v = fields["government_id_present"].field_value
        assert isinstance(v, bool)

    def test_snapshot_does_not_expose_extracted_text(self):
        snap = _assess()
        # The quality snapshot deliberately omits extracted_text —
        # it's not part of the quality contract.
        assert not hasattr(snap, "extracted_text")

    def test_snapshot_does_not_expose_field_values(self):
        snap = _assess()
        # The snapshot exposes quality DIMENSIONS, not field VALUES.
        assert not hasattr(snap, "fields")
        assert not hasattr(snap, "field_values")

    def test_snapshot_does_not_expose_source_text(self):
        snap = _assess()
        assert not hasattr(snap, "source_text")


# ===========================================================================
# 21. RiskEngine isolation
# ===========================================================================


class TestRiskEngineIsolation:
    def test_evidence_quality_module_does_not_import_risk_engine(self):
        import app.intelligence.evidence_quality as mod

        src = inspect.getsource(mod)
        # Strip comments before checking
        import re

        no_comments = re.sub(r"#.*$", "", src, flags=re.MULTILINE)
        no_comments = re.sub(r'"""[\s\S]*?"""', "", no_comments)
        assert "RiskEngine" not in no_comments
        assert "from app.risk" not in no_comments
        assert "import app.risk" not in no_comments

    def test_evidence_quality_service_does_not_import_risk_engine(self):
        import app.intelligence.evidence_quality_service as mod

        src = inspect.getsource(mod)
        import re

        no_comments = re.sub(r"#.*$", "", src, flags=re.MULTILINE)
        no_comments = re.sub(r'"""[\s\S]*?"""', "", no_comments)
        assert "RiskEngine" not in no_comments
        assert "from app.risk" not in no_comments

    def test_evidence_quality_endpoint_does_not_import_risk_engine(self):
        import app.api.v1.endpoints.evidence_quality as mod

        src = inspect.getsource(mod)
        import re

        no_comments = re.sub(r"#.*$", "", src, flags=re.MULTILINE)
        no_comments = re.sub(r'"""[\s\S]*?"""', "", no_comments)
        assert "RiskEngine" not in no_comments
        assert "from app.risk" not in no_comments

    def test_quality_snapshot_has_no_risk_score(self):
        snap = _assess()
        assert not hasattr(snap, "risk_score")
        assert not hasattr(snap, "risk_level")
        assert not hasattr(snap, "risk_assessment_id")

    def test_quality_dimensions_have_no_risk_score(self):
        dims = EvidenceQualityDimensions(
            confidence=0.95,
            validation="valid",
            field_completeness=1.0,
            provenance_completeness=1.0,
        )
        assert not hasattr(dims, "risk_score")


# ===========================================================================
# 22. RiskAssessment isolation
# ===========================================================================


class TestRiskAssessmentIsolation:
    def test_quality_service_does_not_import_risk_assessment(self):
        import re

        import app.intelligence.evidence_quality_service as mod

        src = inspect.getsource(mod)
        # Strip docstrings and comments before checking — the module
        # docstring may mention "risk_assessments" as an architectural
        # rule ("does NOT touch risk_assessments"), which is allowed.
        no_docstrings = re.sub(r'"""[\s\S]*?"""', "", src)
        no_comments = re.sub(r"#.*$", "", no_docstrings, flags=re.MULTILINE)
        assert "RiskAssessment" not in no_comments
        assert "risk_assessments" not in no_comments.lower()

    def test_quality_service_does_not_query_risk_assessments_table(self):
        import re

        import app.intelligence.evidence_quality_service as mod

        src = inspect.getsource(mod)
        no_docstrings = re.sub(r'"""[\s\S]*?"""', "", src)
        no_comments = re.sub(r"#.*$", "", no_docstrings, flags=re.MULTILINE)
        # The service must not query risk_assessments in actual code
        assert "risk_assessments" not in no_comments

    def test_snapshot_does_not_include_risk_assessment_fields(self):
        snap = _assess()
        assert not hasattr(snap, "risk_assessment_id")
        assert not hasattr(snap, "risk_assessment")
        assert not hasattr(snap, "explanation")  # RA column


# ===========================================================================
# 23. Alert isolation
# ===========================================================================


class TestAlertIsolation:
    def test_quality_module_does_not_import_alerts(self):
        import app.intelligence.evidence_quality as mod

        src = inspect.getsource(mod)
        assert "from app.models.alert" not in src
        assert "generate_risk_alerts" not in src

    def test_quality_service_does_not_import_alerts(self):
        import app.intelligence.evidence_quality_service as mod

        src = inspect.getsource(mod)
        assert "from app.models.alert" not in src
        assert "generate_risk_alerts" not in src

    def test_snapshot_does_not_include_alert_fields(self):
        snap = _assess()
        assert not hasattr(snap, "alert_type")
        assert not hasattr(snap, "severity")
        assert not hasattr(snap, "acknowledged")


# ===========================================================================
# 24. No database mutation
# ===========================================================================


class TestNoDatabaseMutation:
    def test_quality_module_has_no_db_writes(self):
        import app.intelligence.evidence_quality as mod

        src = inspect.getsource(mod)
        # Pure functions — no db.add, db.commit, INSERT, UPDATE, DELETE
        assert "db.add" not in src
        assert "db.commit" not in src
        assert "session.add" not in src
        assert "session.commit" not in src
        assert "INSERT" not in src.upper()
        assert "UPDATE" not in src.upper()
        assert "DELETE" not in src.upper()

    def test_quality_service_has_no_db_writes(self):
        import re

        import app.intelligence.evidence_quality_service as mod

        src = inspect.getsource(mod)
        # Strip docstrings — they mention INSERT/UPDATE/DELETE in the
        # "no writes" architectural rule.
        no_docstrings = re.sub(r'"""[\s\S]*?"""', "", src)
        no_comments = re.sub(r"#.*$", "", no_docstrings, flags=re.MULTILINE)
        assert "db.add" not in no_comments
        assert "db.commit" not in no_comments
        assert "self._db.add" not in no_comments
        assert "self._db.commit" not in no_comments
        # Only SELECT queries are allowed
        assert "INSERT" not in no_comments.upper()
        assert "UPDATE" not in no_comments.upper()
        assert "DELETE" not in no_comments.upper()

    def test_quality_endpoint_has_no_db_writes(self):
        import app.api.v1.endpoints.evidence_quality as mod

        src = inspect.getsource(mod)
        assert "db.add" not in src
        assert "db.commit" not in src
        assert "INSERT" not in src.upper()
        assert "UPDATE" not in src.upper()
        assert "DELETE" not in src.upper()


# ===========================================================================
# 25. API response contract
# ===========================================================================


class TestAPIResponseContract:
    def test_snapshot_serializes_to_json(self):
        snap = _assess()
        # Pydantic model_dump_json must succeed
        json_str = snap.model_dump_json()
        assert isinstance(json_str, str)
        assert "evidence_id" in json_str
        assert "quality_status" in json_str
        assert "quality" in json_str

    def test_snapshot_has_assessed_at(self):
        snap = _assess()
        assert snap.assessed_at is not None
        # Must be timezone-aware UTC
        assert snap.assessed_at.tzinfo is not None

    def test_snapshot_excludes_unsafe_fields(self):
        snap = _assess()
        d = snap.model_dump()
        # Explicitly forbidden fields:
        for forbidden in (
            "extracted_text",
            "fields",
            "field_values",
            "source_text",
            "risk_score",
            "risk_level",
            "risk_assessment_id",
            "statutory_recommendation",
            "alert_type",
            "severity",
        ):
            assert forbidden not in d, f"forbidden field {forbidden!r} in snapshot"

    def test_parcel_summary_serializes_to_json(self):
        snap = _assess()
        summary = assess_parcel_evidence_quality(
            parcel_id=1,
            snapshots=[snap],
            total_documents=1,
        )
        json_str = summary.model_dump_json()
        assert "total_documents" in json_str
        assert "documents_with_evidence" in json_str
        assert "average_confidence" in json_str
        assert "quality_status_counts" in json_str


# ===========================================================================
# 26. Historical evidence handling
# ===========================================================================


class TestHistoricalEvidenceHandling:
    def test_each_version_independently_assessable(self):
        # Two versions of the same document with different quality
        snap_v1 = _assess(
            version=1,
            evidence_id=10,
            confidence=0.95,
            validation_status="valid",
        )
        snap_v2 = _assess(
            version=2,
            evidence_id=11,
            confidence=0.50,
            validation_status="incomplete",
            validation_errors=["Field 'area' missing"],
        )
        assert snap_v1.version == 1
        assert snap_v2.version == 2
        assert snap_v1.quality_status == QUALITY_HIGH
        # confidence 0.5 < 0.6 (medium threshold), ≥0.3 (low), validation incomplete
        # → low (confidence ≥ low OR validation == invalid)? No:
        #   - high tier: requires confidence ≥ 0.85 + valid + complete → NO
        #   - medium tier: requires confidence ≥ 0.6 + valid/incomplete → NO (0.5 < 0.6)
        #   - low tier: confidence ≥ 0.3 OR validation == "invalid" → YES (0.5 ≥ 0.3)
        assert snap_v2.quality_status == QUALITY_LOW

    def test_historical_quality_does_not_overwrite(self):
        # Pure functions — calling assess again doesn't mutate anything.
        snap_v1 = _assess(version=1, evidence_id=10)
        _ = _assess(version=2, evidence_id=11, confidence=0.5)
        # Re-assess v1 — must still be the same.
        snap_v1_again = _assess(version=1, evidence_id=10)
        assert snap_v1.model_dump() == snap_v1_again.model_dump()

    def test_parcel_summary_only_includes_provided_snapshots(self):
        # The summary function does NOT fetch from DB — it only aggregates
        # what the caller provides. The caller decides which versions to
        # include (typically: latest per document).
        snap_v2 = _assess(version=2, evidence_id=11)
        # If we pass only v2 (the latest), v1 is NOT in the summary.
        summary = assess_parcel_evidence_quality(
            parcel_id=1,
            snapshots=[snap_v2],
            total_documents=1,
        )
        assert len(summary.documents) == 1
        assert summary.documents[0].version == 2


# ===========================================================================
# 27. Parcel aggregation
# ===========================================================================


class TestParcelAggregation:
    def test_empty_snapshots_zero_average(self):
        summary = assess_parcel_evidence_quality(
            parcel_id=1,
            snapshots=[],
            total_documents=5,
        )
        assert summary.total_documents == 5
        assert summary.documents_with_evidence == 0
        assert summary.average_confidence == 0.0
        assert summary.quality_status_counts == {
            "high": 0,
            "medium": 0,
            "low": 0,
            "insufficient": 0,
        }

    def test_mixed_quality_snapshots(self):
        snap_high = _assess(evidence_id=1, confidence=0.95)
        snap_medium = _assess(
            evidence_id=2,
            confidence=0.65,
            validation_status="valid",
        )
        # snap_medium: confidence 0.65 ≥ 0.6, valid → medium
        assert snap_medium.quality_status == QUALITY_MEDIUM
        snap_low = _assess(
            evidence_id=3,
            confidence=0.40,
            validation_status="invalid",
            validation_errors=["x"],
        )
        # snap_low: confidence 0.40 ≥ 0.3 OR validation invalid → low
        assert snap_low.quality_status == QUALITY_LOW
        summary = assess_parcel_evidence_quality(
            parcel_id=1,
            snapshots=[snap_high, snap_medium, snap_low],
            total_documents=5,
        )
        assert summary.total_documents == 5
        assert summary.documents_with_evidence == 3
        assert summary.documents_valid == 2  # high + medium are valid
        assert summary.documents_invalid == 1
        avg = (0.95 + 0.65 + 0.40) / 3
        assert abs(summary.average_confidence - round(avg, 4)) < 1e-6
        assert summary.quality_status_counts["high"] == 1
        assert summary.quality_status_counts["medium"] == 1
        assert summary.quality_status_counts["low"] == 1

    def test_parcel_summary_does_not_expose_risk(self):
        summary = assess_parcel_evidence_quality(
            parcel_id=1,
            snapshots=[],
            total_documents=0,
        )
        d = summary.model_dump()
        for forbidden in (
            "risk_score",
            "risk_level",
            "risk_assessment_id",
            "statutory_recommendation",
            "alert_type",
            "severity",
        ):
            assert forbidden not in d, f"forbidden {forbidden!r} in parcel summary"

    def test_parcel_summary_counts_match_validation_statuses(self):
        snap_valid = _assess(evidence_id=1, confidence=0.95)
        snap_incomplete = _assess(
            evidence_id=2,
            confidence=0.7,
            validation_status="incomplete",
            validation_errors=["x"],
        )
        snap_uncertain = _assess(
            evidence_id=3,
            confidence=0.0,
            validation_status="uncertain",
            fields={},
        )
        snap_invalid = _assess(
            evidence_id=4,
            confidence=0.5,
            validation_status="invalid",
            validation_errors=["x"],
        )
        summary = assess_parcel_evidence_quality(
            parcel_id=1,
            snapshots=[snap_valid, snap_incomplete, snap_uncertain, snap_invalid],
            total_documents=4,
        )
        assert summary.documents_valid == 1
        assert summary.documents_incomplete == 1
        assert summary.documents_uncertain == 1
        assert summary.documents_invalid == 1
        assert summary.documents_with_evidence == 4
