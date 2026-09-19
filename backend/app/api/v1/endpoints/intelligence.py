"""Layer 5 Document Intelligence API endpoints.

    POST /api/v1/documents/{document_id}/extract  — extract structured data
    GET  /api/v1/documents/{document_id}/extract   — alias for POST (convenience)
    POST /api/v1/parcels/{parcel_id}/documents/extract — extract all parcel docs

These endpoints are READ-ONLY with respect to the existing Document model.
No new tables, no migrations. Extraction results are computed in-memory
and returned to the caller. They are NOT persisted (a future layer can
add persistence if needed).
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.errors import not_found
from app.db.session import get_db
from app.intelligence.models import ExtractionResultResponse
from app.intelligence.service import DocumentIntelligenceService
from app.models.document import Document as DocumentModel

router = APIRouter()


def _get_file_ref(docs: dict[int, Any], doc_id: int) -> str:
    """Safely get file_ref from a docs dict, returning '' if not found."""
    doc = docs.get(doc_id)
    if doc is not None:
        return str(doc.file_ref)
    return ""


@router.post(
    "/documents/{document_id}/extract",
    response_model=ExtractionResultResponse,
)
async def extract_document(
    document_id: int,
    db: AsyncSession = Depends(get_db),  # noqa: B008
):
    """Extract structured data from a single document.

    Runs the OCR provider (currently mock) → field extraction → validation.
    Returns the extraction result with provenance, confidence, and
    validation status.

    The extraction is NOT persisted — it is computed on demand.
    """
    # Verify document exists
    result = await db.execute(
        select(DocumentModel).where(DocumentModel.id == document_id)
    )
    doc = result.scalar_one_or_none()
    if doc is None:
        raise not_found("Document", document_id)

    service = DocumentIntelligenceService(db)
    extraction = await service.extract(document_id)
    if extraction is None:
        raise not_found("Document", document_id)

    return ExtractionResultResponse(
        document_id=extraction.document_id,
        parcel_id=extraction.parcel_id,
        document_type=extraction.document_type,
        file_ref=str(doc.file_ref),
        extracted_text=extraction.extracted_text,
        fields=extraction.fields,
        confidence=extraction.confidence,
        validation_status=extraction.validation_status,
        validation_errors=extraction.validation_errors,
        provider=extraction.provider,
        extracted_at=extraction.extracted_at,
    )


@router.post(
    "/parcels/{parcel_id}/documents/extract",
    response_model=list[ExtractionResultResponse],
)
async def extract_parcel_documents(
    parcel_id: int,
    db: AsyncSession = Depends(get_db),  # noqa: B008
):
    """Extract structured data from all documents for a parcel.

    Runs extraction on each document and returns a list of results.
    """
    service = DocumentIntelligenceService(db)
    results = await service.extract_for_parcel(parcel_id)

    # Load file_refs for the response
    doc_result = await db.execute(
        select(DocumentModel).where(DocumentModel.parcel_id == parcel_id)
    )
    docs = {d.id: d for d in doc_result.scalars().all()}

    return [
        ExtractionResultResponse(
            document_id=r.document_id,
            parcel_id=r.parcel_id,
            document_type=r.document_type,
            file_ref=_get_file_ref(docs, r.document_id),  # type: ignore[arg-type]
            extracted_text=r.extracted_text,
            fields=r.fields,
            confidence=r.confidence,
            validation_status=r.validation_status,
            validation_errors=r.validation_errors,
            provider=r.provider,
            extracted_at=r.extracted_at,
        )
        for r in results
    ]
