"""Evidence Quality service — read-only DB wrapper around the pure
quality functions.

Layer 5 / Step 5 — adds quality retrieval (NOT persistence) for
``DocumentEvidence`` rows. Quality is computed on-demand from existing
evidence; nothing is written to the database.

This service is READ-ONLY with respect to the database:
- SELECT on ``document_evidence`` (no INSERT, UPDATE, DELETE).
- No writes to ``parcels``, ``risk_assessments``, ``alerts``,
  ``audit_logs``, or any Layer 4 table.
- No imports of ``app.risk.*``.

Reuses the existing ``EvidencePersistenceService.get_latest_evidence``
and ``get_parcel_evidence`` methods so query patterns are identical to
Step 3 — no new queries, no N+1.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.intelligence.evidence_quality import (
    EvidenceQualitySnapshot,
    ParcelEvidenceQualitySummary,
    assess_evidence_quality,
    assess_parcel_evidence_quality,
)
from app.intelligence.evidence_service import EvidencePersistenceService
from app.models.document import Document as DocumentModel
from app.models.document_evidence import DocumentEvidence as DocumentEvidenceModel


class EvidenceQualityService:
    """Read-only quality assessment service.

    Usage:
        service = EvidenceQualityService(db)
        snapshot = await service.get_latest_quality(document_id)
        summary = await service.get_parcel_quality(parcel_id)
    """

    def __init__(self, db: AsyncSession):
        self._db = db
        self._persistence = EvidencePersistenceService(db)

    # ------------------------------------------------------------------
    # Document-level quality
    # ------------------------------------------------------------------

    async def get_latest_quality(
        self, document_id: int
    ) -> EvidenceQualitySnapshot | None:
        """Compute the quality snapshot for the latest evidence of a document.

        Returns None if the document has no evidence yet.
        """
        latest = await self._persistence.get_latest_evidence(document_id)
        if latest is None:
            return None
        return self._snapshot_from_row(latest)

    async def get_quality_by_evidence_id(
        self, evidence_id: int
    ) -> EvidenceQualitySnapshot | None:
        """Compute the quality snapshot for a specific evidence row.

        Returns None if the evidence row does not exist.
        """
        result = await self._db.execute(
            select(DocumentEvidenceModel).where(DocumentEvidenceModel.id == evidence_id)
        )
        row = result.scalar_one_or_none()
        if row is None:
            return None
        return self._snapshot_from_row(row)

    # ------------------------------------------------------------------
    # Parcel-level quality
    # ------------------------------------------------------------------

    async def get_parcel_quality(
        self, parcel_id: int
    ) -> ParcelEvidenceQualitySummary | None:
        """Aggregate quality across all documents of a parcel.

        Returns None if the parcel does not exist.

        Uses 2 queries (same as Step 3's parcel evidence view):
        1. SELECT documents WHERE parcel_id = ?
        2. SELECT document_evidence WHERE document_id IN (?, ?, ...)

        Then computes one ``EvidenceQualitySnapshot`` per document that
        has evidence, and aggregates.
        """
        # Verify the parcel exists by checking for any documents.
        docs_result = await self._db.execute(
            select(DocumentModel).where(DocumentModel.parcel_id == parcel_id)
        )
        docs = list(docs_result.scalars().all())
        if not docs:
            # No documents means the parcel either doesn't exist or has
            # no documents. Either way, return None to signal "no data".
            return None

        # Reuse the Step 3 service to get the (doc, latest_evidence) pairs.
        pairs = await self._persistence.get_parcel_evidence(parcel_id)

        snapshots: list[EvidenceQualitySnapshot] = []
        for _doc, evidence in pairs:
            if evidence is not None:
                snapshots.append(self._snapshot_from_row(evidence))

        return assess_parcel_evidence_quality(
            parcel_id=parcel_id,
            snapshots=snapshots,
            total_documents=len(docs),
        )

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _snapshot_from_row(self, ev: DocumentEvidenceModel) -> EvidenceQualitySnapshot:
        """Convert an ORM evidence row into a quality snapshot.

        The ``fields`` JSONB column is read as a plain dict —
        ``calculate_field_completeness`` and
        ``calculate_provenance_completeness`` both accept dicts.
        """
        # The fields JSONB column comes back as a dict[str, Any].
        # The assess_evidence_quality function accepts both Pydantic
        # ExtractedField objects and plain dicts.
        fields_dict: dict[str, Any] = dict(ev.fields or {})

        return assess_evidence_quality(
            evidence_id=int(ev.id),  # type: ignore[arg-type]
            document_id=int(ev.document_id),  # type: ignore[arg-type]
            parcel_id=int(ev.parcel_id),  # type: ignore[arg-type]
            version=int(ev.version),  # type: ignore[arg-type]
            document_type=str(ev.document_type),
            provider=str(ev.provider),
            extraction_version=str(ev.extraction_version),
            confidence=float(ev.confidence),
            validation_status=str(ev.validation_status),
            validation_errors=list(ev.validation_errors or []),
            fields=fields_dict,
            assessed_at=datetime.now(UTC),
        )
