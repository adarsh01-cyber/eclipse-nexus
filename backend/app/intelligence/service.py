"""Document Intelligence extraction service.

Orchestrates OCR → field extraction → validation → provenance tracking.
Reads from the existing Document model (no schema changes).
Produces ExtractionResult objects (in-memory, not persisted).

Layer 5 / Step 2: now uses a provider chain.

When ``OCR_PROVIDER == "auto"`` (default):
  1. Try the real ``LocalOCRProvider``.
  2. If it returns text → use real result, ``provider`` is the real
     provider name (``"pdf-text"``, ``"tesseract"``, ``"text-file"``).
  3. If real OCR returns empty text (file missing/unreadable) and
     ``OCR_ALLOW_MOCK_FALLBACK`` is True → fall back to the
     deterministic ``MockOCRProvider``; ``provider="mock-fallback"``.
  4. Else → return an empty ``provider="real-unavailable"`` result.

When ``OCR_PROVIDER == "real"``:
  - Same as ``auto`` but NEVER falls back to mock.

When ``OCR_PROVIDER == "mock"``:
  - Always uses the deterministic ``MockOCRProvider`` (Step 1
    behaviour). ``provider="mock"``.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.intelligence import config as intel_config
from app.intelligence.config import (
    PROVIDER_MOCK_FALLBACK,
    PROVIDER_REAL_UNAVAILABLE,
    SUPPORTED_DOCUMENT_TYPES,
)
from app.intelligence.extractor import extract_fields, get_expected_fields
from app.intelligence.models import ExtractedField, ExtractionResult
from app.intelligence.ocr import LocalOCRProvider, MockOCRProvider, OCRProvider
from app.intelligence.validator import validate_extraction
from app.models.document import Document as DocumentModel


class DocumentIntelligenceService:
    """Orchestrates document extraction.

    Usage:
        service = DocumentIntelligenceService(db)
        result = await service.extract(document_id)
    """

    def __init__(
        self,
        db: AsyncSession,
        ocr_provider: OCRProvider | None = None,
    ):
        self._db = db
        # If caller injects a provider, use it as-is (no chain).
        self._injected_provider = ocr_provider
        # Always have a real + mock available for the chain.
        self._local = LocalOCRProvider()
        self._mock = MockOCRProvider()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def extract(self, document_id: int) -> ExtractionResult | None:
        """Extract structured data from a document.

        1. Load the Document from DB
        2. Run the configured OCR provider chain
        3. Extract structured fields via regex
        4. Validate the extraction
        5. Return ExtractionResult with full provenance

        Returns None if the document doesn't exist.
        """
        # 1. Load document
        result = await self._db.execute(
            select(DocumentModel).where(DocumentModel.id == document_id)
        )
        doc = result.scalar_one_or_none()
        if doc is None:
            return None

        doc_type = str(doc.document_type)
        file_ref = str(doc.file_ref)
        mime = str(doc.mime_type) if doc.mime_type else None

        # 2. Run OCR via the configured chain
        text, ocr_confidence, provider_name = self._run_ocr(file_ref, mime, doc_type)

        # 3. Extract fields (real extractor always runs — even on empty
        # text it returns the expected field set with None values).
        fields = extract_fields(text, doc_type)

        # 4. Validate
        validation_status, validation_errors = validate_extraction(doc_type, fields)

        # 5. Compute overall confidence
        if fields:
            field_confidence = sum(f.confidence for f in fields.values()) / len(fields)
        else:
            field_confidence = 0.0

        # When real OCR was unavailable, do not let an inflated mock
        # confidence hide the fact that we have no real evidence.
        if provider_name == PROVIDER_REAL_UNAVAILABLE:
            overall_confidence = 0.0
        elif provider_name == PROVIDER_MOCK_FALLBACK:
            # Mark clearly: this is mock data, not real evidence.
            overall_confidence = round((ocr_confidence + field_confidence) / 2.0, 4)
        else:
            overall_confidence = round((ocr_confidence + field_confidence) / 2.0, 4)

        return ExtractionResult(
            document_id=int(doc.id),  # type: ignore[arg-type]
            document_type=doc_type,
            parcel_id=int(doc.parcel_id),  # type: ignore[arg-type]
            extracted_text=text,
            fields=fields,
            confidence=overall_confidence,
            validation_status=validation_status,
            validation_errors=validation_errors,
            provider=provider_name,
            extracted_at=datetime.now(UTC),
        )

    async def extract_for_parcel(self, parcel_id: int) -> list[ExtractionResult]:
        """Extract all documents for a parcel."""
        result = await self._db.execute(
            select(DocumentModel).where(DocumentModel.parcel_id == parcel_id)
        )
        docs = result.scalars().all()

        results: list[ExtractionResult] = []
        for doc in docs:
            extraction = await self.extract(int(doc.id))  # type: ignore[arg-type]
            if extraction is not None:
                results.append(extraction)
        return results

    # ------------------------------------------------------------------
    # Provider chain
    # ------------------------------------------------------------------

    def _run_ocr(
        self,
        file_ref: str,
        mime_type: str | None,
        document_type: str,
    ) -> tuple[str, float, str]:
        """Run the configured OCR provider chain.

        Returns ``(text, confidence, provider_name)``.

        Reads ``OCR_PROVIDER`` and ``OCR_ALLOW_MOCK_FALLBACK`` from
        the config module dynamically so tests can override them
        at runtime.
        """
        # If a provider was injected (e.g. for tests), use it directly.
        if self._injected_provider is not None:
            return self._injected_provider.extract_text(
                file_ref, mime_type, document_type
            )

        mode = (intel_config.OCR_PROVIDER or "auto").lower()

        if mode == "mock":
            return self._mock.extract_text(file_ref, mime_type, document_type)

        # auto / real → try real first
        text, conf, name = self._local.extract_text(file_ref, mime_type, document_type)
        if text.strip():
            return text, conf, name

        # Real OCR unavailable.
        if mode == "real":
            return "", 0.0, PROVIDER_REAL_UNAVAILABLE

        # mode == "auto"
        if intel_config.OCR_ALLOW_MOCK_FALLBACK:
            m_text, m_conf, _ = self._mock.extract_text(
                file_ref, mime_type, document_type
            )
            return m_text, m_conf, PROVIDER_MOCK_FALLBACK
        return "", 0.0, PROVIDER_REAL_UNAVAILABLE


# ---------------------------------------------------------------------------
# Convenience helpers — exported for tests / introspection
# ---------------------------------------------------------------------------


def list_supported_document_types() -> frozenset[str]:
    """Return the set of supported document types."""
    return SUPPORTED_DOCUMENT_TYPES


def empty_fields_for(document_type: str) -> dict[str, ExtractedField]:
    """Return the expected field set for a document type with all values None.

    Useful for callers that want to render the expected schema even
    before extraction runs.
    """
    return {
        name: ExtractedField(
            field_name=name,
            field_value=None,
            confidence=0.0,
            source_text=None,
            page=None,
        )
        for name in get_expected_fields(document_type)
    }
