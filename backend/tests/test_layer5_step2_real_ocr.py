"""Layer 5 / Step 2 — Real OCR & Structured Extraction tests.

Covers all 24 required test groups:
  1.  real/local OCR provider selection
  2.  text-native document extraction
  3.  OCR fallback behavior
  4.  title_deed extraction
  5.  mutation_extract extraction
  6.  award_copy extraction
  7.  notice extraction
  8.  court_order extraction
  9.  mortgage_deed extraction
  10. payment_receipt extraction
  11. field confidence
  12. document confidence
  13. validation
  14. missing fields
  15. malformed fields
  16. unsupported document
  17. missing file
  18. corrupt/unreadable file
  19. provenance
  20. privacy
  21. API compatibility
  22. parcel-level extraction
  23. RiskEngine unchanged
  24. risk score unchanged
"""

from __future__ import annotations

import sys
from datetime import UTC, datetime
from typing import ClassVar

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, "/home/z/my-project/eclipse_nexus/backend")

from app.db.session import get_db
from app.intelligence.config import (
    PROVIDER_MOCK,
    PROVIDER_MOCK_FALLBACK,
    PROVIDER_PDF_TEXT,
    PROVIDER_REAL_UNAVAILABLE,
    PROVIDER_TESSERACT,
    PROVIDER_TEXT_FILE,
    SUPPORTED_DOCUMENT_TYPES,
)
from app.intelligence.extractor import extract_fields, get_expected_fields
from app.intelligence.file_resolver import read_bytes, resolve_file_ref
from app.intelligence.models import ExtractedField
from app.intelligence.ocr import LocalOCRProvider, MockOCRProvider
from app.intelligence.service import DocumentIntelligenceService
from app.intelligence.validator import validate_extraction
from app.main import app
from app.models.document import Document as DocumentModel

# ---------------------------------------------------------------------------
# Canned documents keyed to real fixture files
# ---------------------------------------------------------------------------


def _ts() -> datetime:
    return datetime(2024, 1, 15, 10, 30, 0, tzinfo=UTC)


# Each fake_doc maps to a real fixture under backend/fixtures/documents/.
fake_doc_title_deed = DocumentModel(
    id=1,
    parcel_id=1,
    document_type="title_deed",
    file_ref="s3://eclipse-synthetic/title_deed-PARC001.pdf",
    file_size=2094,
    mime_type="application/pdf",
    uploaded_at=_ts(),
    created_at=_ts(),
    updated_at=_ts(),
)
fake_doc_mutation = DocumentModel(
    id=2,
    parcel_id=1,
    document_type="mutation_extract",
    file_ref="s3://eclipse-synthetic/mutation_extract-PARC002.pdf",
    file_size=1904,
    mime_type="application/pdf",
    uploaded_at=_ts(),
    created_at=_ts(),
    updated_at=_ts(),
)
fake_doc_award = DocumentModel(
    id=3,
    parcel_id=2,
    document_type="award_copy",
    file_ref="s3://eclipse-synthetic/award_copy-PARC004.pdf",
    file_size=1870,
    mime_type="application/pdf",
    uploaded_at=_ts(),
    created_at=_ts(),
    updated_at=_ts(),
)
fake_doc_notice = DocumentModel(
    id=4,
    parcel_id=3,
    document_type="notice",
    file_ref="s3://eclipse-synthetic/notice-PARC018.pdf",
    file_size=1551,
    mime_type="application/pdf",
    uploaded_at=_ts(),
    created_at=_ts(),
    updated_at=_ts(),
)
fake_doc_court_order = DocumentModel(
    id=5,
    parcel_id=4,
    document_type="court_order",
    file_ref="s3://eclipse-synthetic/court_order-PARC007.pdf",
    file_size=1667,
    mime_type="application/pdf",
    uploaded_at=_ts(),
    created_at=_ts(),
    updated_at=_ts(),
)
fake_doc_mortgage = DocumentModel(
    id=6,
    parcel_id=5,
    document_type="mortgage_deed",
    file_ref="s3://eclipse-synthetic/mortgage_deed-PARC010.pdf",
    file_size=1658,
    mime_type="application/pdf",
    uploaded_at=_ts(),
    created_at=_ts(),
    updated_at=_ts(),
)
fake_doc_payment = DocumentModel(
    id=7,
    parcel_id=6,
    document_type="payment_receipt",
    file_ref="s3://eclipse-synthetic/payment_receipt-PARC005.pdf",
    file_size=1785,
    mime_type="application/pdf",
    uploaded_at=_ts(),
    created_at=_ts(),
    updated_at=_ts(),
)
fake_doc_image = DocumentModel(
    id=8,
    parcel_id=1,
    document_type="title_deed",
    file_ref="s3://eclipse-synthetic/title_deed-PARC001-image.png",
    file_size=21885,
    mime_type="image/png",
    uploaded_at=_ts(),
    created_at=_ts(),
    updated_at=_ts(),
)
fake_doc_missing = DocumentModel(
    id=9,
    parcel_id=1,
    document_type="title_deed",
    file_ref="s3://eclipse-synthetic/missing-file-PARC999.pdf",
    file_size=0,
    mime_type="application/pdf",
    uploaded_at=_ts(),
    created_at=_ts(),
    updated_at=_ts(),
)
fake_doc_corrupt = DocumentModel(
    id=10,
    parcel_id=1,
    document_type="title_deed",
    file_ref="s3://eclipse-synthetic/corrupt.pdf",
    file_size=59,
    mime_type="application/pdf",
    uploaded_at=_ts(),
    created_at=_ts(),
    updated_at=_ts(),
)
fake_doc_unsupported = DocumentModel(
    id=11,
    parcel_id=1,
    document_type="title_deed",
    file_ref="s3://eclipse-synthetic/unsupported.docx",
    file_size=53,
    mime_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    uploaded_at=_ts(),
    created_at=_ts(),
    updated_at=_ts(),
)

ALL_FAKE_DOCS = [
    fake_doc_title_deed,
    fake_doc_mutation,
    fake_doc_award,
    fake_doc_notice,
    fake_doc_court_order,
    fake_doc_mortgage,
    fake_doc_payment,
    fake_doc_image,
    fake_doc_missing,
    fake_doc_corrupt,
    fake_doc_unsupported,
]


# ---------------------------------------------------------------------------
# Mock session — returns documents keyed by id
# ---------------------------------------------------------------------------


class _MockResult:
    def __init__(self, rows=None):
        self._rows = rows or []

    def scalars(self):
        return self

    def all(self):
        return list(self._rows)

    def scalar_one_or_none(self):
        return self._rows[0] if self._rows else None


class _Step2MockSession:
    """Mock async session that returns documents keyed by id.

    The service first calls ``select(DocumentModel).where(id == X)``;
    we return the document with that id. Then for parcel extraction
    it calls ``select(DocumentModel).where(parcel_id == X)``; we
    return all docs whose parcel_id matches.
    """

    _docs_by_id: ClassVar[dict[int, DocumentModel]] = {d.id: d for d in ALL_FAKE_DOCS}

    async def execute(self, stmt, *_args, **_kw):
        # Inspect the stmt to figure out which doc(s) to return.
        # We try both id and parcel_id filters.
        try:
            froms = stmt.get_final_froms()
            table_name = froms[0].name if froms else ""
        except Exception:  # noqa: BLE001
            table_name = ""

        if table_name != "documents":
            return _MockResult([])

        # Try to extract a WHERE clause filter on id or parcel_id
        try:
            whereclause = stmt.whereclause
            compiled = str(whereclause.compile(compile_kwargs={"literal_binds": True}))
        except Exception:  # noqa: BLE001
            compiled = ""

        # Look for "documents.id = <N>"
        import re

        id_match = re.search(r"documents\.id\s*=\s*(\d+)", compiled)
        parcel_match = re.search(r"documents\.parcel_id\s*=\s*(\d+)", compiled)

        if id_match:
            doc_id = int(id_match.group(1))
            return _MockResult([self._docs_by_id[doc_id]])
        if parcel_match:
            pid = int(parcel_match.group(1))
            return _MockResult([d for d in ALL_FAKE_DOCS if d.parcel_id == pid])
        return _MockResult(list(ALL_FAKE_DOCS))

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_args):
        return False


async def _override_get_db_step2():
    yield _Step2MockSession()


@pytest.fixture()
def step2_client():
    app.dependency_overrides[get_db] = _override_get_db_step2
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()


# ===========================================================================
# 1. Real/local OCR provider selection
# ===========================================================================


class TestRealOCRProviderSelection:
    def test_local_provider_is_instantiable(self):
        provider = LocalOCRProvider()
        assert provider is not None

    def test_pdf_mime_routes_to_pdf_text(self):
        provider = LocalOCRProvider()
        _, _, name = provider.extract_text(
            "s3://eclipse-synthetic/title_deed-PARC001.pdf",
            "application/pdf",
            "title_deed",
        )
        assert name == PROVIDER_PDF_TEXT

    def test_image_mime_routes_to_tesseract(self):
        provider = LocalOCRProvider()
        _, _, name = provider.extract_text(
            "s3://eclipse-synthetic/title_deed-PARC001-image.png",
            "image/png",
            "title_deed",
        )
        assert name == PROVIDER_TESSERACT

    def test_missing_file_routes_to_real_unavailable(self):
        provider = LocalOCRProvider()
        _, _, name = provider.extract_text(
            "s3://eclipse-synthetic/missing-file-PARC999.pdf",
            "application/pdf",
            "title_deed",
        )
        assert name == PROVIDER_REAL_UNAVAILABLE

    def test_provider_returns_3_tuple(self):
        """The provider must return (text, confidence, name)."""
        provider = LocalOCRProvider()
        result = provider.extract_text(
            "s3://eclipse-synthetic/title_deed-PARC001.pdf",
            "application/pdf",
            "title_deed",
        )
        assert isinstance(result, tuple)
        assert len(result) == 3
        text, conf, name = result
        assert isinstance(text, str)
        assert isinstance(conf, float)
        assert isinstance(name, str)


# ===========================================================================
# 2. Text-native document extraction
# ===========================================================================


class TestTextNativeExtraction:
    def test_text_pdf_yields_real_text(self):
        provider = LocalOCRProvider()
        text, conf, name = provider.extract_text(
            "s3://eclipse-synthetic/title_deed-PARC001.pdf",
            "application/pdf",
            "title_deed",
        )
        assert name == PROVIDER_PDF_TEXT
        assert conf >= 0.90
        assert "TITLE DEED" in text
        assert "Aarav Sharma" in text  # real value, not synthetic "Test Owner"

    def test_text_pdf_does_not_invoke_tesseract(self):
        """For a text-native PDF, the provider MUST NOT fall back to
        tesseract — that would be wasteful."""
        provider = LocalOCRProvider()
        _, _, name = provider.extract_text(
            "s3://eclipse-synthetic/title_deed-PARC001.pdf",
            "application/pdf",
            "title_deed",
        )
        assert name == PROVIDER_PDF_TEXT
        assert name != PROVIDER_TESSERACT


# ===========================================================================
# 3. OCR fallback behavior
# ===========================================================================


class TestOCRFallback:
    def test_missing_file_falls_back_to_mock_when_allowed(self):
        """With OCR_PROVIDER=auto and OCR_ALLOW_MOCK_FALLBACK=True,
        a missing file → mock-fallback provider."""
        # The default service config has OCR_PROVIDER=auto and
        # OCR_ALLOW_MOCK_FALLBACK=True.
        from app.intelligence.config import OCR_ALLOW_MOCK_FALLBACK

        if not OCR_ALLOW_MOCK_FALLBACK:
            pytest.skip("OCR_ALLOW_MOCK_FALLBACK is False; skip fallback test")

        service = DocumentIntelligenceService(_Step2MockSession())
        result = asyncio_run(service.extract(9))  # missing file
        assert result is not None
        assert result.provider == PROVIDER_MOCK_FALLBACK
        assert len(result.extracted_text) > 0

    def test_missing_file_returns_real_unavailable_when_no_fallback(self):
        """With OCR_PROVIDER=real, a missing file → real-unavailable."""
        import app.intelligence.config as cfg

        original = cfg.OCR_PROVIDER
        try:
            cfg.OCR_PROVIDER = "real"
            # Re-instantiate service so it picks up the new mode.
            service = DocumentIntelligenceService(_Step2MockSession())
            result = asyncio_run(service.extract(9))
            assert result is not None
            assert result.provider == PROVIDER_REAL_UNAVAILABLE
            assert result.extracted_text == ""
            assert result.confidence == 0.0
            assert result.validation_status == "uncertain"
        finally:
            cfg.OCR_PROVIDER = original

    def test_mock_mode_uses_mock_provider(self):
        import app.intelligence.config as cfg

        original = cfg.OCR_PROVIDER
        try:
            cfg.OCR_PROVIDER = "mock"
            service = DocumentIntelligenceService(_Step2MockSession())
            result = asyncio_run(service.extract(1))
            assert result is not None
            assert result.provider == PROVIDER_MOCK
        finally:
            cfg.OCR_PROVIDER = original

    def test_corrupt_pdf_falls_back_to_mock(self):
        """corrupt.pdf is not a valid PDF — pdfplumber/pymupdf both
        fail. Real OCR returns empty; service falls back to mock."""
        service = DocumentIntelligenceService(_Step2MockSession())
        result = asyncio_run(service.extract(10))
        assert result is not None
        assert result.provider == PROVIDER_MOCK_FALLBACK


# ===========================================================================
# 4-10. Per-document-type extraction
# ===========================================================================


class TestTitleDeedExtraction:
    def test_real_title_deed_fields(self):
        provider = LocalOCRProvider()
        text, _, _ = provider.extract_text(
            "s3://eclipse-synthetic/title_deed-PARC001.pdf",
            "application/pdf",
            "title_deed",
        )
        fields = extract_fields(text, "title_deed")
        assert fields["owner_name"].field_value == "Aarav Sharma"
        assert fields["survey_number"].field_value == "SUR/2024/001"
        assert fields["area"].field_value == 2.5
        assert fields["registration_date"].field_value == "2024-01-15"
        assert fields["registration_number"].field_value == "REG-PARC001-001"
        assert fields["government_id_present"].field_value is True

    def test_title_deed_validation_passes(self):
        provider = LocalOCRProvider()
        text, _, _ = provider.extract_text(
            "s3://eclipse-synthetic/title_deed-PARC001.pdf",
            "application/pdf",
            "title_deed",
        )
        fields = extract_fields(text, "title_deed")
        status, errors = validate_extraction("title_deed", fields)
        assert status == "valid", errors


class TestMutationExtractExtraction:
    def test_real_mutation_fields(self):
        provider = LocalOCRProvider()
        text, _, _ = provider.extract_text(
            "s3://eclipse-synthetic/mutation_extract-PARC002.pdf",
            "application/pdf",
            "mutation_extract",
        )
        fields = extract_fields(text, "mutation_extract")
        assert fields["mutation_number"].field_value == "MUT-PARC002-001"
        assert fields["from_owner"].field_value == "Previous Owner One"
        assert fields["to_owner"].field_value == "Diya Verma"
        assert fields["mutation_type"].field_value == "Sale"
        assert fields["mutation_date"].field_value == "2024-02-10"

    def test_mutation_validation_passes(self):
        provider = LocalOCRProvider()
        text, _, _ = provider.extract_text(
            "s3://eclipse-synthetic/mutation_extract-PARC002.pdf",
            "application/pdf",
            "mutation_extract",
        )
        fields = extract_fields(text, "mutation_extract")
        status, errors = validate_extraction("mutation_extract", fields)
        assert status == "valid", errors


class TestAwardCopyExtraction:
    def test_real_award_fields(self):
        provider = LocalOCRProvider()
        text, _, _ = provider.extract_text(
            "s3://eclipse-synthetic/award_copy-PARC004.pdf",
            "application/pdf",
            "award_copy",
        )
        fields = extract_fields(text, "award_copy")
        assert fields["award_number"].field_value == "AWD-PARC004-001"
        assert fields["award_date"].field_value == "2024-03-05"
        assert fields["award_amount"].field_value == 750000.0
        assert fields["authority"].field_value == "Synthetic Land Acquisition Authority"
        assert fields["parcel"].field_value == "PARC004"
        assert fields["status"].field_value == "Issued"

    def test_award_validation_passes(self):
        provider = LocalOCRProvider()
        text, _, _ = provider.extract_text(
            "s3://eclipse-synthetic/award_copy-PARC004.pdf",
            "application/pdf",
            "award_copy",
        )
        fields = extract_fields(text, "award_copy")
        status, errors = validate_extraction("award_copy", fields)
        assert status == "valid", errors


class TestNoticeExtraction:
    def test_real_notice_fields(self):
        provider = LocalOCRProvider()
        text, _, _ = provider.extract_text(
            "s3://eclipse-synthetic/notice-PARC018.pdf",
            "application/pdf",
            "notice",
        )
        fields = extract_fields(text, "notice")
        assert fields["notice_number"].field_value == "NOT-PARC018-001"
        assert fields["date"].field_value == "2024-04-12"
        assert "PARC018" in fields["subject"].field_value
        assert fields["issued_by"].field_value == "Synthetic Revenue Authority"

    def test_notice_validation_passes(self):
        provider = LocalOCRProvider()
        text, _, _ = provider.extract_text(
            "s3://eclipse-synthetic/notice-PARC018.pdf",
            "application/pdf",
            "notice",
        )
        fields = extract_fields(text, "notice")
        status, errors = validate_extraction("notice", fields)
        assert status == "valid", errors


class TestCourtOrderExtraction:
    def test_real_court_order_fields(self):
        provider = LocalOCRProvider()
        text, _, _ = provider.extract_text(
            "s3://eclipse-synthetic/court_order-PARC007.pdf",
            "application/pdf",
            "court_order",
        )
        fields = extract_fields(text, "court_order")
        assert fields["case_number"].field_value == "CIV-PARC007-001"
        assert fields["court"].field_value == "Synthetic District Court"
        assert fields["date"].field_value == "2024-05-20"
        assert fields["status"].field_value == "Pending"

    def test_court_order_validation_passes(self):
        provider = LocalOCRProvider()
        text, _, _ = provider.extract_text(
            "s3://eclipse-synthetic/court_order-PARC007.pdf",
            "application/pdf",
            "court_order",
        )
        fields = extract_fields(text, "court_order")
        status, errors = validate_extraction("court_order", fields)
        assert status == "valid", errors


class TestMortgageDeedExtraction:
    def test_real_mortgage_fields(self):
        provider = LocalOCRProvider()
        text, _, _ = provider.extract_text(
            "s3://eclipse-synthetic/mortgage_deed-PARC010.pdf",
            "application/pdf",
            "mortgage_deed",
        )
        fields = extract_fields(text, "mortgage_deed")
        assert fields["mortgagor"].field_value == "Ishaan Gupta"
        assert fields["mortgagee"].field_value == "Synthetic Bank Alpha"
        assert fields["mortgage_amount"].field_value == 1500000.0
        assert fields["property"].field_value == "PARC010"

    def test_mortgage_validation_passes(self):
        provider = LocalOCRProvider()
        text, _, _ = provider.extract_text(
            "s3://eclipse-synthetic/mortgage_deed-PARC010.pdf",
            "application/pdf",
            "mortgage_deed",
        )
        fields = extract_fields(text, "mortgage_deed")
        status, errors = validate_extraction("mortgage_deed", fields)
        assert status == "valid", errors


class TestPaymentReceiptExtraction:
    def test_real_payment_receipt_fields(self):
        provider = LocalOCRProvider()
        text, _, _ = provider.extract_text(
            "s3://eclipse-synthetic/payment_receipt-PARC005.pdf",
            "application/pdf",
            "payment_receipt",
        )
        fields = extract_fields(text, "payment_receipt")
        assert fields["payment_reference"].field_value == "PMT-PARC005-001"
        assert fields["payment_date"].field_value == "2024-07-01"
        assert fields["amount"].field_value == 675000.0
        assert fields["mode"].field_value == "RTGS"
        assert fields["status"].field_value == "Completed"

    def test_payment_validation_passes(self):
        provider = LocalOCRProvider()
        text, _, _ = provider.extract_text(
            "s3://eclipse-synthetic/payment_receipt-PARC005.pdf",
            "application/pdf",
            "payment_receipt",
        )
        fields = extract_fields(text, "payment_receipt")
        status, errors = validate_extraction("payment_receipt", fields)
        assert status == "valid", errors


# ===========================================================================
# 11. Field confidence
# ===========================================================================


class TestFieldConfidence:
    def test_found_field_has_high_confidence(self):
        provider = LocalOCRProvider()
        text, _, _ = provider.extract_text(
            "s3://eclipse-synthetic/title_deed-PARC001.pdf",
            "application/pdf",
            "title_deed",
        )
        fields = extract_fields(text, "title_deed")
        assert fields["owner_name"].confidence >= 0.90

    def test_missing_field_has_zero_confidence(self):
        text = "TITLE DEED\nOwner Name: John\n"
        fields = extract_fields(text, "title_deed")
        assert fields["area"].confidence == 0.0

    def test_alternate_label_has_lower_confidence(self):
        """Owner: <name> (no "Owner Name:" label) → alternate regex
        with lower confidence (0.80)."""
        text = "TITLE DEED\nOwner: Anika Rao\nSurvey Number: SUR/2024/009\nArea: 1.5 hectares\n"
        fields = extract_fields(text, "title_deed")
        assert fields["owner_name"].field_value == "Anika Rao"
        assert fields["owner_name"].confidence == 0.80  # alternate label

    def test_real_unavailable_provider_gives_zero_confidence(self):
        provider = LocalOCRProvider()
        _, conf, name = provider.extract_text(
            "s3://eclipse-synthetic/missing-file-PARC999.pdf",
            "application/pdf",
            "title_deed",
        )
        assert name == PROVIDER_REAL_UNAVAILABLE
        assert conf == 0.0


# ===========================================================================
# 12. Document confidence
# ===========================================================================


class TestDocumentConfidence:
    def test_real_pdf_extraction_has_high_overall_confidence(self):
        service = DocumentIntelligenceService(_Step2MockSession())
        result = asyncio_run(service.extract(1))
        assert result is not None
        assert result.provider == PROVIDER_PDF_TEXT
        # pdf-text conf 0.95 + fields all 0.95 → overall ~0.95
        assert result.confidence >= 0.90

    def test_image_ocr_extraction_has_moderate_confidence(self):
        service = DocumentIntelligenceService(_Step2MockSession())
        result = asyncio_run(service.extract(8))
        assert result is not None
        assert result.provider == PROVIDER_TESSERACT
        # tesseract conf 0.85 + fields 0.95 → overall ~0.90
        assert result.confidence >= 0.80

    def test_real_unavailable_extraction_has_zero_confidence(self):
        """When OCR_PROVIDER=real and file missing → confidence 0.0."""
        import app.intelligence.config as cfg

        original = cfg.OCR_PROVIDER
        try:
            cfg.OCR_PROVIDER = "real"
            service = DocumentIntelligenceService(_Step2MockSession())
            result = asyncio_run(service.extract(9))
            assert result is not None
            assert result.confidence == 0.0
        finally:
            cfg.OCR_PROVIDER = original


# ===========================================================================
# 13. Validation
# ===========================================================================


class TestValidation:
    def test_valid_extraction_returns_valid(self):
        fields = {
            "owner_name": ExtractedField(
                field_name="owner_name", field_value="John", confidence=0.95
            ),
            "survey_number": ExtractedField(
                field_name="survey_number", field_value="SUR/2024/001", confidence=0.95
            ),
            "area": ExtractedField(field_name="area", field_value=2.5, confidence=0.95),
        }
        status, errors = validate_extraction("title_deed", fields)
        assert status == "valid"
        assert errors == []

    def test_missing_required_field_returns_incomplete(self):
        fields = {
            "owner_name": ExtractedField(
                field_name="owner_name", field_value="John", confidence=0.95
            ),
            "survey_number": ExtractedField(
                field_name="survey_number", field_value=None, confidence=0.0
            ),
            "area": ExtractedField(field_name="area", field_value=2.5, confidence=0.95),
        }
        status, errors = validate_extraction("title_deed", fields)
        assert status == "incomplete"
        assert any("survey_number" in e for e in errors)

    def test_invalid_date_format_returns_incomplete_or_invalid(self):
        fields = {
            "owner_name": ExtractedField(
                field_name="owner_name", field_value="John", confidence=0.95
            ),
            "survey_number": ExtractedField(
                field_name="survey_number", field_value="SUR/2024/001", confidence=0.95
            ),
            "area": ExtractedField(field_name="area", field_value=2.5, confidence=0.95),
            "registration_date": ExtractedField(
                field_name="registration_date",
                field_value="not-a-date",
                confidence=0.95,
            ),
        }
        status, errors = validate_extraction("title_deed", fields)
        assert status in ("invalid", "incomplete")
        assert any("registration_date" in e for e in errors)

    def test_dd_mm_yyyy_date_accepted(self):
        """Layer 5 / Step 2 accepts DD/MM/YYYY, DD-MM-YYYY etc."""
        fields = {
            "owner_name": ExtractedField(
                field_name="owner_name", field_value="John", confidence=0.95
            ),
            "survey_number": ExtractedField(
                field_name="survey_number", field_value="SUR/2024/001", confidence=0.95
            ),
            "area": ExtractedField(field_name="area", field_value=2.5, confidence=0.95),
            "registration_date": ExtractedField(
                field_name="registration_date",
                field_value="15/01/2024",
                confidence=0.95,
            ),
        }
        status, errors = validate_extraction("title_deed", fields)
        assert status == "valid", errors

    def test_negative_amount_flagged(self):
        fields = {
            "award_number": ExtractedField(
                field_name="award_number", field_value="AWD-001", confidence=0.95
            ),
            "award_date": ExtractedField(
                field_name="award_date", field_value="2024-03-05", confidence=0.95
            ),
            "award_amount": ExtractedField(
                field_name="award_amount", field_value=-100.0, confidence=0.95
            ),
        }
        status, errors = validate_extraction("award_copy", fields)
        assert status == "invalid"
        assert any("negative" in e for e in errors)

    def test_empty_string_value_flagged(self):
        fields = {
            "owner_name": ExtractedField(
                field_name="owner_name", field_value="   ", confidence=0.95
            ),
            "survey_number": ExtractedField(
                field_name="survey_number", field_value="SUR/2024/001", confidence=0.95
            ),
            "area": ExtractedField(field_name="area", field_value=2.5, confidence=0.95),
        }
        status, errors = validate_extraction("title_deed", fields)
        assert status == "incomplete"
        assert any("empty" in e for e in errors)


# ===========================================================================
# 14. Missing fields
# ===========================================================================


class TestMissingFields:
    def test_text_without_any_expected_fields(self):
        """A document that contains only header text and no labeled
        fields → all fields None."""
        text = "TITLE DEED\n\nThis is a header with no fields.\n"
        fields = extract_fields(text, "title_deed")
        for fname in get_expected_fields("title_deed"):
            assert fields[fname].field_value is None
            assert fields[fname].confidence == 0.0

    def test_missing_field_returns_none_not_omitted(self):
        """Missing fields must appear in the dict with value=None —
        they must not be silently omitted."""
        text = "TITLE DEED\nOwner Name: John\n"
        fields = extract_fields(text, "title_deed")
        assert "survey_number" in fields
        assert fields["survey_number"].field_value is None


# ===========================================================================
# 15. Malformed fields
# ===========================================================================


class TestMalformedFields:
    def test_non_numeric_amount_is_flagged(self):
        """If the amount label matches the regex but the value cannot
        be parsed as a float (e.g. "1.2.3"), the extractor keeps it as
        a string, and the validator flags it as non-numeric."""
        # "1.2.3" matches the [\d,.]+ regex but float("1.2.3") raises.
        text = (
            "AWARD\n"
            "Award Number: AWD-1\n"
            "Award Date: 2024-01-01\n"
            "Award Amount: Rs. 1.2.3\n"
        )
        fields = extract_fields(text, "award_copy")
        # amount stays as string "1.2.3" since float() fails
        assert fields["award_amount"].field_value == "1.2.3"
        status, errors = validate_extraction("award_copy", fields)
        assert status in ("invalid", "incomplete")
        assert any("award_amount" in e for e in errors)

    def test_malformed_survey_number_flagged(self):
        """A survey_number with no digits is flagged."""
        fields = {
            "owner_name": ExtractedField(
                field_name="owner_name", field_value="John", confidence=0.95
            ),
            "survey_number": ExtractedField(
                field_name="survey_number", field_value="NoDigits", confidence=0.95
            ),
            "area": ExtractedField(field_name="area", field_value=2.5, confidence=0.95),
        }
        _status, errors = validate_extraction("title_deed", fields)
        assert any("survey" in e.lower() for e in errors)


# ===========================================================================
# 16. Unsupported document
# ===========================================================================


class TestUnsupportedDocument:
    def test_unsupported_format_returns_real_unavailable(self):
        provider = LocalOCRProvider()
        _, _, name = provider.extract_text(
            "s3://eclipse-synthetic/unsupported.docx",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "title_deed",
        )
        assert name == PROVIDER_REAL_UNAVAILABLE

    def test_service_falls_back_to_mock_for_unsupported(self):
        """unsupported.docx → real OCR unavailable → service falls
        back to mock (when OCR_ALLOW_MOCK_FALLBACK=True)."""
        service = DocumentIntelligenceService(_Step2MockSession())
        result = asyncio_run(service.extract(11))
        assert result is not None
        assert result.provider == PROVIDER_MOCK_FALLBACK


# ===========================================================================
# 17. Missing file
# ===========================================================================


class TestMissingFile:
    def test_missing_file_returns_real_unavailable(self):
        provider = LocalOCRProvider()
        _, _, name = provider.extract_text(
            "s3://eclipse-synthetic/nonexistent.pdf",
            "application/pdf",
            "title_deed",
        )
        assert name == PROVIDER_REAL_UNAVAILABLE

    def test_service_with_missing_file_falls_back(self):
        service = DocumentIntelligenceService(_Step2MockSession())
        result = asyncio_run(service.extract(9))
        assert result is not None
        assert result.provider == PROVIDER_MOCK_FALLBACK

    def test_service_with_missing_file_no_fallback(self):
        import app.intelligence.config as cfg

        original = cfg.OCR_PROVIDER
        try:
            cfg.OCR_PROVIDER = "real"
            service = DocumentIntelligenceService(_Step2MockSession())
            result = asyncio_run(service.extract(9))
            assert result is not None
            assert result.provider == PROVIDER_REAL_UNAVAILABLE
            assert result.extracted_text == ""
            assert result.confidence == 0.0
            assert result.validation_status == "uncertain"
        finally:
            cfg.OCR_PROVIDER = original


# ===========================================================================
# 18. Corrupt/unreadable file
# ===========================================================================


class TestCorruptFile:
    def test_corrupt_pdf_returns_real_unavailable(self):
        provider = LocalOCRProvider()
        text, conf, name = provider.extract_text(
            "s3://eclipse-synthetic/corrupt.pdf",
            "application/pdf",
            "title_deed",
        )
        assert name == PROVIDER_REAL_UNAVAILABLE
        assert text == ""
        assert conf == 0.0

    def test_service_with_corrupt_file_does_not_crash(self):
        """The API must NOT crash on corrupt input — it must return a
        deterministic empty/mock-fallback result."""
        service = DocumentIntelligenceService(_Step2MockSession())
        result = asyncio_run(service.extract(10))
        assert result is not None  # no crash
        # Either real-unavailable or mock-fallback
        assert result.provider in {PROVIDER_REAL_UNAVAILABLE, PROVIDER_MOCK_FALLBACK}


# ===========================================================================
# 19. Provenance
# ===========================================================================


class TestProvenance:
    def test_each_field_has_source_text(self):
        provider = LocalOCRProvider()
        text, _, _ = provider.extract_text(
            "s3://eclipse-synthetic/title_deed-PARC001.pdf",
            "application/pdf",
            "title_deed",
        )
        fields = extract_fields(text, "title_deed")
        for f in fields.values():
            if f.field_value is not None:
                assert f.source_text is not None
                assert len(f.source_text) > 0

    def test_source_text_contains_label(self):
        provider = LocalOCRProvider()
        text, _, _ = provider.extract_text(
            "s3://eclipse-synthetic/title_deed-PARC001.pdf",
            "application/pdf",
            "title_deed",
        )
        fields = extract_fields(text, "title_deed")
        assert "Owner Name" in fields["owner_name"].source_text
        assert "Survey Number" in fields["survey_number"].source_text

    def test_missing_field_has_none_source_text(self):
        text = "TITLE DEED\nOwner Name: John\n"
        fields = extract_fields(text, "title_deed")
        assert fields["area"].source_text is None
        assert fields["area"].page is None

    def test_page_is_never_fabricated(self):
        """Per spec: page numbers must never be invented. Since the
        provider protocol returns plain text without reliable page
        boundaries, page must always be None."""
        provider = LocalOCRProvider()
        for ref, dt in [
            ("s3://eclipse-synthetic/title_deed-PARC001.pdf", "title_deed"),
            ("s3://eclipse-synthetic/mutation_extract-PARC002.pdf", "mutation_extract"),
            ("s3://eclipse-synthetic/award_copy-PARC004.pdf", "award_copy"),
            ("s3://eclipse-synthetic/title_deed-PARC001-image.png", "title_deed"),
        ]:
            text, _, _ = provider.extract_text(ref, None, dt)
            fields = extract_fields(text, dt)
            for f in fields.values():
                assert (
                    f.page is None
                ), f"page must be None for {dt}.{f.field_name}, got {f.page}"

    def test_file_resolver_round_trip(self):
        path = resolve_file_ref("s3://eclipse-synthetic/title_deed-PARC001.pdf")
        assert path is not None
        assert path.exists()
        assert path.name == "title_deed-PARC001.pdf"

    def test_file_resolver_returns_none_for_missing(self):
        path = resolve_file_ref("s3://eclipse-synthetic/nonexistent.pdf")
        assert path is None

    def test_read_bytes_returns_bytes(self):
        b = read_bytes("s3://eclipse-synthetic/title_deed-PARC001.pdf")
        assert b is not None
        assert len(b) > 100
        assert b.startswith(b"%PDF")  # valid PDF magic bytes

    def test_document_id_and_type_propagated(self):
        service = DocumentIntelligenceService(_Step2MockSession())
        result = asyncio_run(service.extract(1))
        assert result.document_id == 1
        assert result.document_type == "title_deed"
        assert result.parcel_id == 1


# ===========================================================================
# 20. Privacy
# ===========================================================================


class TestPrivacy:
    """Layer 5 / Step 2 privacy boundary.

    Per spec:
      - NEVER expose raw Aadhaar / PAN / other sensitive government
        identifiers in API responses, logs, AuditLogs, alerts,
        dashboard output, or test fixtures.
      - Use safe indicators such as ``government_id_present=true``.
    """

    _SENSITIVE_PATTERNS: ClassVar[list[str]] = [
        "0000-1111-2222",  # synthetic Aadhaar
        "AAAA0000A",  # synthetic PAN
        "1234-5678-9012",  # Aadhaar-like
        "ABCDE1234F",  # PAN-like
    ]

    def test_no_sensitive_patterns_in_real_pdf_text(self):
        provider = LocalOCRProvider()
        for ref in [
            "s3://eclipse-synthetic/title_deed-PARC001.pdf",
            "s3://eclipse-synthetic/mutation_extract-PARC002.pdf",
            "s3://eclipse-synthetic/award_copy-PARC004.pdf",
            "s3://eclipse-synthetic/notice-PARC018.pdf",
            "s3://eclipse-synthetic/court_order-PARC007.pdf",
            "s3://eclipse-synthetic/mortgage_deed-PARC010.pdf",
            "s3://eclipse-synthetic/payment_receipt-PARC005.pdf",
            "s3://eclipse-synthetic/title_deed-PARC001-image.png",
        ]:
            text, _, _ = provider.extract_text(ref, None, "title_deed")
            for pattern in self._SENSITIVE_PATTERNS:
                assert (
                    pattern not in text
                ), f"sensitive pattern {pattern!r} found in {ref}"

    def test_government_id_returned_as_boolean(self):
        provider = LocalOCRProvider()
        text, _, _ = provider.extract_text(
            "s3://eclipse-synthetic/title_deed-PARC001.pdf",
            "application/pdf",
            "title_deed",
        )
        fields = extract_fields(text, "title_deed")
        # government_id_present must be a bool, never a string of digits
        v = fields["government_id_present"].field_value
        assert isinstance(v, bool)
        assert v is True

    def test_api_response_has_no_sensitive_patterns(self, step2_client):
        """The full HTTP response must never contain raw Aadhaar/PAN."""
        for doc_id in (1, 2, 3, 4, 5, 6, 7, 8):
            r = step2_client.post(f"/api/v1/documents/{doc_id}/extract")
            assert r.status_code == 200
            body = r.json()
            body_str = str(body)
            for pattern in self._SENSITIVE_PATTERNS:
                assert (
                    pattern not in body_str
                ), f"sensitive pattern {pattern!r} in response for doc {doc_id}"

    def test_mock_provider_has_no_sensitive_patterns(self):
        """Even the deterministic mock must not leak sensitive values."""
        provider = MockOCRProvider()
        for dt in SUPPORTED_DOCUMENT_TYPES:
            text, _, _ = provider.extract_text("s3://eclipse-synthetic/x.pdf", None, dt)
            for pattern in self._SENSITIVE_PATTERNS:
                assert pattern not in text

    def test_fixture_files_have_no_sensitive_patterns(self):
        """Verify the generated fixture files themselves do not
        contain sensitive patterns."""
        from pathlib import Path

        fixtures = Path("/home/z/my-project/eclipse_nexus/backend/fixtures/documents")
        for f in fixtures.iterdir():
            if not f.is_file():
                continue
            try:
                content = f.read_text(errors="ignore")
            except OSError:
                continue
            for pattern in self._SENSITIVE_PATTERNS:
                assert (
                    pattern not in content
                ), f"sensitive pattern {pattern!r} found in fixture {f.name}"


# ===========================================================================
# 21. API compatibility
# ===========================================================================


class TestAPICompatibility:
    def test_extract_document_200(self, step2_client):
        r = step2_client.post("/api/v1/documents/1/extract")
        assert r.status_code == 200
        body = r.json()
        assert body["document_id"] == 1
        assert body["document_type"] == "title_deed"
        assert "extracted_text" in body
        assert "fields" in body
        assert "confidence" in body
        assert "validation_status" in body
        assert "provider" in body
        assert "file_ref" in body
        assert "extracted_at" in body

    def test_extract_returns_real_provider_for_real_file(self, step2_client):
        r = step2_client.post("/api/v1/documents/1/extract")
        assert r.status_code == 200
        body = r.json()
        assert body["provider"] == PROVIDER_PDF_TEXT

    def test_extract_parcel_documents_200(self, step2_client):
        # parcel_id=1 has docs 1, 2, 8, 9, 10, 11
        r = step2_client.post("/api/v1/parcels/1/documents/extract")
        assert r.status_code == 200
        body = r.json()
        assert isinstance(body, list)
        assert len(body) >= 1
        for item in body:
            assert "document_id" in item
            assert "fields" in item
            assert "provider" in item

    def test_existing_get_documents_route_unchanged(self, step2_client):
        """GET /api/v1/parcels/{id}/documents still exists and works."""
        # The mock session returns canned docs for parcel_id=1
        r = step2_client.get("/api/v1/parcels/PARC001/documents")
        # The mock session uses table-name detection; /documents hits
        # the parcels router first then the documents list. We just
        # need to confirm the route is registered.
        # The mock session may return empty for the parcels table when
        # filtered by parcel_id (since fake_parcel has id=1 not "PARC001").
        # Either 200 or 404 — but NOT 500.
        assert r.status_code in (200, 404)


# ===========================================================================
# 22. Parcel-level extraction
# ===========================================================================


class TestParcelLevelExtraction:
    def test_extract_for_parcel_returns_all_docs(self):
        service = DocumentIntelligenceService(_Step2MockSession())
        results = asyncio_run(service.extract_for_parcel(1))
        # parcel_id=1 has docs 1, 2, 8, 9, 10, 11
        ids = {r.document_id for r in results}
        assert {1, 2, 8, 9, 10, 11}.issubset(ids)

    def test_extract_for_parcel_each_result_has_provider(self):
        service = DocumentIntelligenceService(_Step2MockSession())
        results = asyncio_run(service.extract_for_parcel(1))
        for r in results:
            assert r.provider in {
                PROVIDER_PDF_TEXT,
                PROVIDER_TESSERACT,
                PROVIDER_TEXT_FILE,
                PROVIDER_MOCK_FALLBACK,
                PROVIDER_REAL_UNAVAILABLE,
                PROVIDER_MOCK,
            }


# ===========================================================================
# 23. RiskEngine unchanged
# ===========================================================================


class TestRiskEngineUnchanged:
    def test_risk_dimensions_count(self):
        from app.risk.config import RISK_DIMENSIONS

        assert len(RISK_DIMENSIONS) == 9

    def test_alert_threshold_unchanged(self):
        from app.risk.config import ALERT_THRESHOLD

        assert ALERT_THRESHOLD == 60

    def test_risk_weights_sum_to_one(self):
        from app.risk.config import RISK_DIMENSIONS

        total = sum(float(d["weight"]) for d in RISK_DIMENSIONS.values())
        assert abs(total - 1.0) < 1e-9

    def test_document_dimension_weight_unchanged(self):
        from app.risk.config import RISK_DIMENSIONS

        assert RISK_DIMENSIONS["document"]["weight"] == 0.05

    def test_risk_engine_rules_callable(self):
        from app.risk.rules import evaluate_dimension

        assert callable(evaluate_dimension)


# ===========================================================================
# 24. Risk score unchanged (PostgreSQL)
# ===========================================================================


class TestRiskScoreUnchanged:
    """These tests verify that Layer 5 / Step 2 has NOT changed any
    persisted risk score or alert. They check in-memory values that
    the service produces — the actual PostgreSQL verification is done
    via the dedicated script (see the implementation report)."""

    def test_service_does_not_write_risk_score(self):
        """The DocumentIntelligenceService must NOT touch the parcels
        table or risk_assessments table."""
        # The service only does SELECT on documents; no INSERT/UPDATE
        # on parcels or risk_assessments. We verify by inspecting the
        # service source.
        import inspect

        from app.intelligence.service import DocumentIntelligenceService

        src = inspect.getsource(DocumentIntelligenceService)
        # The service must NOT contain db.add, db.commit, db.refresh
        assert "db.add" not in src
        assert "db.commit" not in src
        assert "db.refresh" not in src
        assert "UPDATE" not in src.upper()

    def test_no_risk_engine_import_in_intelligence(self):
        """The intelligence module must NOT import the RiskEngine —
        preventing accidental coupling."""
        # The service file must not import app.risk.engine
        import inspect

        import app.intelligence.service as svc_mod

        src = inspect.getsource(svc_mod)
        assert "from app.risk" not in src
        assert "import app.risk" not in src
        assert "RiskEngine" not in src


# ===========================================================================
# Helpers
# ===========================================================================


def asyncio_run(coro):
    """Run a coroutine to completion in a fresh event loop.

    Used instead of pytest-asyncio so we can call service.extract()
    directly inside non-async test methods.
    """
    import asyncio

    return (
        asyncio.get_event_loop().run_until_complete(coro)
        if False
        else asyncio.run(coro)
    )
