"""Layer 5 / Step 3 — Document Evidence persistence API endpoints.

Endpoints added:

    POST /api/v1/documents/{document_id}/evidence
        Run extraction, persist the result as a new versioned evidence
        record. Returns the persisted evidence.

    GET  /api/v1/documents/{document_id}/evidence
        Returns the full evidence history for a document (oldest-first).

    GET  /api/v1/documents/{document_id}/evidence/latest
        Returns the highest-version evidence record for a document.

    GET  /api/v1/parcels/{parcel_id}/evidence
        Returns one entry per document of the parcel, each with its
        latest evidence record (or None if no evidence yet).

Backward compatibility:
    The existing Step 1/2 endpoints remain unchanged:
        POST /api/v1/documents/{document_id}/extract
        POST /api/v1/parcels/{parcel_id}/documents/extract

    Those endpoints continue to compute extractions on-demand and do
    NOT persist anything. Persistence is opt-in via the new
    ``/evidence`` routes.

Privacy:
    The persisted ``fields`` JSONB column preserves field-level
    provenance (source_text, page) exactly as the extractor produced
    it. The extractor already converts any "Government ID" pattern to
    a boolean ``government_id_present`` flag, so raw Aadhaar/PAN
    values are never persisted in the first place. Defense-in-depth:
    the ``EvidencePersistenceService._build_audit_log`` scrubs the
    audit JSON for sensitive patterns before INSERT.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.errors import not_found
from app.db.session import get_db
from app.intelligence.evidence_service import EvidencePersistenceService
from app.models.document import Document as DocumentModel
from app.models.document_evidence import DocumentEvidence as DocumentEvidenceModel
from app.models.parcel import Parcel as ParcelModel
from app.schemas.document_evidence import (
    DocumentEvidenceListResponse,
    DocumentEvidenceResponse,
    ParcelEvidenceItem,
    ParcelEvidenceResponse,
)

router = APIRouter()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


async def _get_document_or_404(db: AsyncSession, document_id: int) -> DocumentModel:
    """Resolve a Document by its PK, or raise 404."""
    result = await db.execute(
        select(DocumentModel).where(DocumentModel.id == document_id)
    )
    doc = result.scalar_one_or_none()
    if doc is None:
        raise not_found("Document", document_id)
    return doc


async def _get_parcel_by_pk_or_404(db: AsyncSession, parcel_id: int) -> int:
    """Resolve a Parcel PK and return its id, or raise 404.

    We deliberately select ONLY the id column (not the full Parcel row)
    so this endpoint works on SQLite test DBs that lack the PostGIS
    ``geometry`` column, and so we don't unnecessarily hydrate a large
    row just to validate existence.
    """
    result = await db.execute(select(ParcelModel.id).where(ParcelModel.id == parcel_id))
    pid = result.scalar_one_or_none()
    if pid is None:
        raise not_found("Parcel", parcel_id)
    return int(pid)


def _serialize_evidence(ev: DocumentEvidenceModel) -> DocumentEvidenceResponse:
    """Convert an ORM row to the API response model.

    The ``fields`` JSONB column is read straight from PostgreSQL as a
    Python dict. We pass it through to DocumentEvidenceResponse.fields
    unchanged — the schema validates each entry against ExtractedField.
    """
    return DocumentEvidenceResponse(
        id=int(ev.id),  # type: ignore[arg-type]
        document_id=int(ev.document_id),  # type: ignore[arg-type]
        parcel_id=int(ev.parcel_id),  # type: ignore[arg-type]
        version=int(ev.version),  # type: ignore[arg-type]
        document_type=str(ev.document_type),
        extracted_text=str(ev.extracted_text or ""),
        fields=dict(ev.fields or {}),
        confidence=float(ev.confidence),
        validation_status=str(ev.validation_status),
        validation_errors=list(ev.validation_errors or []),
        provider=str(ev.provider),
        extraction_version=str(ev.extraction_version),
        extracted_at=ev.extracted_at,  # type: ignore[arg-type]
        created_at=ev.created_at,  # type: ignore[arg-type]
        updated_at=ev.updated_at,  # type: ignore[arg-type]
    )


# ---------------------------------------------------------------------------
# POST /documents/{document_id}/evidence
# ---------------------------------------------------------------------------


@router.post(
    "/documents/{document_id}/evidence",
    response_model=DocumentEvidenceResponse,
    status_code=status.HTTP_201_CREATED,
)
async def persist_document_evidence(
    document_id: int,
    db: AsyncSession = Depends(get_db),  # noqa: B008
):
    """Run extraction and persist the result as a new evidence record.

    Each call creates a new versioned evidence row. Repeated calls
    produce versions 1, 2, 3, ... — historical evidence is never
    overwritten. See the Step 3 report for the versioning strategy.

    Returns 404 if the document does not exist.
    """
    # Validate document exists (also gives a clean 404 before we touch
    # the evidence table).
    await _get_document_or_404(db, document_id)

    service = EvidencePersistenceService(db)
    try:
        evidence = await service.persist_extraction(document_id)
    except Exception as exc:
        # The service rolls back on IntegrityError; re-raise other errors.
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Evidence persistence failed: {type(exc).__name__}",
        ) from exc

    if evidence is None:
        raise not_found("Document", document_id)

    return _serialize_evidence(evidence)


# ---------------------------------------------------------------------------
# GET /documents/{document_id}/evidence
# ---------------------------------------------------------------------------


@router.get(
    "/documents/{document_id}/evidence",
    response_model=DocumentEvidenceListResponse,
)
async def get_document_evidence_history(
    document_id: int,
    db: AsyncSession = Depends(get_db),  # noqa: B008
):
    """Return the full evidence history for a document (oldest-first)."""
    await _get_document_or_404(db, document_id)

    service = EvidencePersistenceService(db)
    rows = await service.get_evidence_history(document_id)
    latest_version = max((int(r.version) for r in rows), default=None)  # type: ignore[arg-type]

    return DocumentEvidenceListResponse(
        document_id=document_id,
        parcel_id=int(rows[0].parcel_id) if rows else 0,  # type: ignore[arg-type]
        total=len(rows),
        latest_version=latest_version,
        evidence=[_serialize_evidence(r) for r in rows],
    )


# ---------------------------------------------------------------------------
# GET /documents/{document_id}/evidence/latest
# ---------------------------------------------------------------------------


@router.get(
    "/documents/{document_id}/evidence/latest",
    response_model=DocumentEvidenceResponse,
)
async def get_latest_document_evidence(
    document_id: int,
    db: AsyncSession = Depends(get_db),  # noqa: B008
):
    """Return the highest-version evidence record for a document.

    Selection is deterministic: ``ORDER BY version DESC LIMIT 1``.
    Returns 404 if the document does not exist OR has no evidence yet.
    """
    await _get_document_or_404(db, document_id)

    service = EvidencePersistenceService(db)
    latest = await service.get_latest_evidence(document_id)
    if latest is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No evidence found for document: {document_id}",
        )
    return _serialize_evidence(latest)


# ---------------------------------------------------------------------------
# GET /parcels/{parcel_id}/evidence
# ---------------------------------------------------------------------------


@router.get(
    "/parcels/{parcel_id}/evidence",
    response_model=ParcelEvidenceResponse,
)
async def get_parcel_evidence(
    parcel_id: int,
    db: AsyncSession = Depends(get_db),  # noqa: B008
):
    """Return the latest evidence per document for a parcel.

    For each document belonging to the parcel, returns the document
    metadata plus its highest-version evidence record (or None if no
    evidence has been persisted yet). One query is used to fetch all
    latest evidence — no N+1.
    """
    await _get_parcel_by_pk_or_404(db, parcel_id)

    service = EvidencePersistenceService(db)
    pairs = await service.get_parcel_evidence(parcel_id)

    items: list[ParcelEvidenceItem] = []
    docs_with_evidence = 0
    for doc, latest in pairs:
        if latest is not None:
            docs_with_evidence += 1
        items.append(
            ParcelEvidenceItem(
                parcel_id=int(doc.parcel_id),  # type: ignore[arg-type]
                document_id=int(doc.id),  # type: ignore[arg-type]
                document_type=str(doc.document_type),
                file_ref=str(doc.file_ref),
                latest_evidence=_serialize_evidence(latest) if latest else None,
            )
        )

    return ParcelEvidenceResponse(
        parcel_id=parcel_id,
        total_documents=len(items),
        documents_with_evidence=docs_with_evidence,
        documents=items,
    )
