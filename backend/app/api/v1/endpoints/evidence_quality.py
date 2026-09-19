"""Layer 5 / Step 5 — Evidence Quality API endpoints.

Endpoints added:

    GET /api/v1/documents/{document_id}/evidence/latest/quality
        Compute the quality snapshot for the latest evidence of a document.

    GET /api/v1/documents/{document_id}/evidence/{evidence_id}/quality
        Compute the quality snapshot for a specific historical evidence row.

    GET /api/v1/parcels/{parcel_id}/evidence/quality
        Aggregate quality across all documents of a parcel.

Backward compatibility:
    All existing Step 1-4 endpoints remain unchanged.

Privacy:
    The quality snapshot contains ONLY safe metadata — no extracted_text,
    no field values, no source_text, no Aadhaar/PAN. Government ID
    presence is represented as a boolean (``government_id_present``)
    if such a field exists, but the raw identifier is never included.

RiskEngine isolation:
    This module does NOT import or call ``app.risk.*``. The quality
    snapshot contains NO ``risk_score``, ``risk_level``,
    ``risk_assessment_id``, ``statutory_recommendation``, or alert info.
    The contract is EVIDENCE-ONLY.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.errors import not_found
from app.db.session import get_db
from app.intelligence.evidence_quality import (
    EvidenceQualitySnapshot,
    ParcelEvidenceQualitySummary,
)
from app.intelligence.evidence_quality_service import EvidenceQualityService
from app.models.document import Document as DocumentModel
from app.models.parcel import Parcel as ParcelModel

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


# ---------------------------------------------------------------------------
# GET /documents/{document_id}/evidence/latest/quality
# ---------------------------------------------------------------------------


@router.get(
    "/documents/{document_id}/evidence/latest/quality",
    response_model=EvidenceQualitySnapshot,
)
async def get_latest_evidence_quality(
    document_id: int,
    db: AsyncSession = Depends(get_db),  # noqa: B008
):
    """Compute the quality snapshot for the latest evidence of a document.

    The snapshot is computed on-demand from the persisted evidence
    row. Nothing is written to the database.

    Returns 404 if the document does not exist.
    Returns 404 if the document has no evidence yet.
    """
    await _get_document_or_404(db, document_id)

    service = EvidenceQualityService(db)
    snapshot = await service.get_latest_quality(document_id)
    if snapshot is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No evidence found for document: {document_id}",
        )
    return snapshot


# ---------------------------------------------------------------------------
# GET /documents/{document_id}/evidence/{evidence_id}/quality
# ---------------------------------------------------------------------------


@router.get(
    "/documents/{document_id}/evidence/{evidence_id}/quality",
    response_model=EvidenceQualitySnapshot,
)
async def get_evidence_quality_by_id(
    document_id: int,
    evidence_id: int,
    db: AsyncSession = Depends(get_db),  # noqa: B008
):
    """Compute the quality snapshot for a specific historical evidence row.

    Quality is computed on-demand — nothing is written to the database.
    Historical evidence remains independently assessable (the row is
    never mutated; only read).

    Returns 404 if the document does not exist.
    Returns 404 if the evidence row does not exist OR does not belong
    to the specified document (defensive — the ``document_id`` in the
    URL must match the row's ``document_id``).
    """
    await _get_document_or_404(db, document_id)

    service = EvidenceQualityService(db)
    snapshot = await service.get_quality_by_evidence_id(evidence_id)
    if snapshot is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No evidence found with id: {evidence_id}",
        )
    # Defensive: ensure the evidence belongs to the URL's document.
    if snapshot.document_id != document_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=(
                f"Evidence {evidence_id} does not belong to document " f"{document_id}"
            ),
        )
    return snapshot


# ---------------------------------------------------------------------------
# GET /parcels/{parcel_id}/evidence/quality
# ---------------------------------------------------------------------------


@router.get(
    "/parcels/{parcel_id}/evidence/quality",
    response_model=ParcelEvidenceQualitySummary,
)
async def get_parcel_evidence_quality(
    parcel_id: int,
    db: AsyncSession = Depends(get_db),  # noqa: B008
):
    """Aggregate evidence quality across all documents of a parcel.

    Returns one ``EvidenceQualitySnapshot`` per document that has
    evidence (only the latest version per document). Documents
    without evidence are counted in ``total_documents`` but do not
    produce a snapshot.

    This is NOT a parcel risk score. It is a document evidence quality
    aggregate. The RiskEngine is NOT consulted.

    Returns 404 if the parcel does not exist or has no documents.
    """
    await _get_parcel_by_pk_or_404(db, parcel_id)

    service = EvidenceQualityService(db)
    summary = await service.get_parcel_quality(parcel_id)
    if summary is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No documents found for parcel: {parcel_id}",
        )
    return summary
