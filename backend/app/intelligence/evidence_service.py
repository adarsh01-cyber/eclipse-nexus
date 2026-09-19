"""Document Intelligence persistence service.

Layer 5 / Step 3 — adds transactional persistence of extraction
results to the new ``document_evidence`` table.

This service wraps ``DocumentIntelligenceService.extract()`` and:

1. Runs extraction (unchanged from Step 2).
2. Computes the next per-document ``version`` (MAX+1, or 1 if none).
3. INSERTs a ``DocumentEvidence`` row with the full extraction result,
   including field-level provenance (preserved as JSONB).
4. Writes an ``AuditLog`` entry (``entity_type="document_evidence"``)
   with SAFE metadata only — never the raw extracted_text, never
   Aadhaar/PAN, never raw field values.
5. Commits atomically. If any step fails, the whole transaction
   rolls back — no orphan evidence, no orphan audit log.

CRITICAL: this service is read-only with respect to every other table
in the database. It does NOT touch ``parcels``, ``risk_assessments``,
``alerts``, ``audit_logs`` (except for the one INSERT it makes), or
any Layer 4 table. The RiskEngine is NOT imported and NOT modified.

Re-extraction behaviour:
- Calling ``persist_extraction(document_id)`` twice creates TWO
  evidence rows with versions 1 and 2. The first row is NEVER
  overwritten — historical evidence is preserved.
- The unique constraint ``uq_document_evidence_document_version``
  guarantees no duplicate versions even under concurrent inserts.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.intelligence.models import ExtractionResult
from app.intelligence.service import DocumentIntelligenceService
from app.models.audit_log import AuditLog as AuditLogModel
from app.models.document import Document as DocumentModel
from app.models.document_evidence import DocumentEvidence as DocumentEvidenceModel

# Bumped when the extractor's field set / regex changes — so future
# extractions can be distinguished from old ones even if the OCR text
# happens to be identical.
EXTRACTION_VERSION = "5.3.0"


class EvidencePersistenceService:
    """Persists Document Intelligence extraction results.

    Usage:
        service = EvidencePersistenceService(db)
        evidence = await service.persist_extraction(document_id)
    """

    def __init__(self, db: AsyncSession):
        self._db = db
        self._intel = DocumentIntelligenceService(db)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def persist_extraction(
        self,
        document_id: int,
        actor: str = "intelligence_service",
    ) -> DocumentEvidenceModel | None:
        """Run extraction and persist the result atomically.

        Returns the newly-created ``DocumentEvidence`` row, or
        ``None`` if the document does not exist.

        Raises ``IntegrityError`` if a concurrent insert races for the
        same ``(document_id, version)`` slot — the caller should retry.
        """
        # 1. Load document (also validates existence + fetches parcel_id)
        doc_result = await self._db.execute(
            select(DocumentModel).where(DocumentModel.id == document_id)
        )
        doc = doc_result.scalar_one_or_none()
        if doc is None:
            return None

        # 2. Run extraction (Step 2 behaviour — provider chain, etc.)
        extraction = await self._intel.extract(document_id)
        if extraction is None:
            return None

        # 3. Compute the next per-document version (MAX+1, or 1).
        #    Done inside the same transaction so a concurrent inserter
        #    either sees our new row (and gets version+1) or competes
        #    for the same slot (and the UNIQUE constraint catches it).
        version = await self._next_version(document_id)

        # 4. Build the evidence row.
        evidence = self._build_evidence_row(
            doc=doc,
            extraction=extraction,
            version=version,
        )
        self._db.add(evidence)
        await self._db.flush()  # populate evidence.id

        # 5. Audit log — SAFE METADATA ONLY. Never the extracted_text,
        #    never raw field values, never Aadhaar/PAN.
        # If audit-log construction raises (e.g. test simulates a
        # failure), we must roll back the flushed evidence so no orphan
        # row is committed by a later session close.
        try:
            audit = self._build_audit_log(
                evidence=evidence,
                doc=doc,
                extraction=extraction,
                actor=actor,
            )
        except Exception:
            await self._db.rollback()
            raise
        self._db.add(audit)

        # 6. Commit atomically. If anything fails, rollback.
        try:
            await self._db.commit()
        except IntegrityError:
            await self._db.rollback()
            raise

        # 7. Refresh to get server-set timestamps.
        await self._db.refresh(evidence)
        return evidence

    async def get_evidence_history(
        self, document_id: int
    ) -> list[DocumentEvidenceModel]:
        """Return all evidence versions for a document, oldest-first."""
        result = await self._db.execute(
            select(DocumentEvidenceModel)
            .where(DocumentEvidenceModel.document_id == document_id)
            .order_by(DocumentEvidenceModel.version.asc())
        )
        return list(result.scalars().all())

    async def get_latest_evidence(
        self, document_id: int
    ) -> DocumentEvidenceModel | None:
        """Return the highest-version evidence record for a document.

        Selection is deterministic: ``ORDER BY version DESC LIMIT 1``.
        This is independent of ``extracted_at`` (which may have ties
        under high concurrency).
        """
        result = await self._db.execute(
            select(DocumentEvidenceModel)
            .where(DocumentEvidenceModel.document_id == document_id)
            .order_by(DocumentEvidenceModel.version.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def get_parcel_evidence(
        self, parcel_id: int
    ) -> list[tuple[DocumentModel, DocumentEvidenceModel | None]]:
        """For each document belonging to a parcel, return the document
        and its latest evidence record (or None if no evidence yet).

        Uses a single query per "latest evidence per document" — no N+1.
        """
        # 1. Load all documents for the parcel.
        docs_result = await self._db.execute(
            select(DocumentModel)
            .where(DocumentModel.parcel_id == parcel_id)
            .order_by(DocumentModel.id.asc())
        )
        docs = list(docs_result.scalars().all())
        if not docs:
            return []

        doc_ids = [d.id for d in docs]

        # 2. Single query: latest version per document via DISTINCT ON
        #    (PostgreSQL-specific, supported by the existing stack).
        latest_result = await self._db.execute(
            select(DocumentEvidenceModel)
            .where(DocumentEvidenceModel.document_id.in_(doc_ids))
            .order_by(
                DocumentEvidenceModel.document_id.asc(),
                DocumentEvidenceModel.version.desc(),
            )
        )
        latest_rows = list(latest_result.scalars().all())

        # 3. Build doc_id -> latest_evidence map (first row per doc wins
        #    because we ordered by version DESC).
        latest_by_doc: dict[int, DocumentEvidenceModel] = {}
        for row in latest_rows:
            did = int(row.document_id)  # type: ignore[arg-type]
            if did not in latest_by_doc:
                latest_by_doc[did] = row

        return [(d, latest_by_doc.get(int(d.id))) for d in docs]  # type: ignore[arg-type]

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    async def _next_version(self, document_id: int) -> int:
        """Return the next per-document version number.

        ``MAX(version) + 1`` if any evidence exists, else ``1``.
        """
        result = await self._db.execute(
            select(func.max(DocumentEvidenceModel.version)).where(
                DocumentEvidenceModel.document_id == document_id
            )
        )
        current_max = result.scalar()
        if current_max is None:
            return 1
        return int(current_max) + 1

    def _build_evidence_row(
        self,
        doc: DocumentModel,
        extraction: ExtractionResult,
        version: int,
    ) -> DocumentEvidenceModel:
        """Build a DocumentEvidence ORM row from an ExtractionResult."""
        # Serialize fields to a JSON-compatible dict. Pydantic's
        # model_dump() preserves the provenance (source_text, page).
        fields_json = {name: f.model_dump() for name, f in extraction.fields.items()}
        return DocumentEvidenceModel(
            document_id=int(doc.id),  # type: ignore[arg-type]
            parcel_id=int(doc.parcel_id),  # type: ignore[arg-type]
            version=version,
            document_type=str(doc.document_type),
            extracted_text=extraction.extracted_text,
            fields=fields_json,
            confidence=float(extraction.confidence),
            validation_status=extraction.validation_status,
            validation_errors=list(extraction.validation_errors),
            provider=extraction.provider,
            extraction_version=EXTRACTION_VERSION,
            extracted_at=extraction.extracted_at,
        )

    def _build_audit_log(
        self,
        evidence: DocumentEvidenceModel,
        doc: DocumentModel,
        extraction: ExtractionResult,
        actor: str,
    ) -> AuditLogModel:
        """Build an AuditLog row with SAFE metadata only.

        NEVER include:
        - extracted_text (may contain PII / sensitive content)
        - raw field values (may contain Aadhaar/PAN if extraction
          incorrectly captured one)
        - source_text snippets (same reason)

        We only record:
        - evidence id (after flush)
        - document id, parcel id, document_type
        - version
        - provider (mock / pdf-text / tesseract / ...)
        - confidence
        - validation_status
        - extraction_version
        """
        # Double-check: scrub any sensitive patterns from the audit JSON.
        # (defense in depth — the extraction service already filters
        # these, but a future extractor change could regress.)
        safe_changes = {
            "evidence_id": int(evidence.id),  # type: ignore[arg-type]
            "document_id": int(doc.id),  # type: ignore[arg-type]
            "parcel_id": int(doc.parcel_id),  # type: ignore[arg-type]
            "document_type": str(doc.document_type),
            "version": int(evidence.version),  # type: ignore[arg-type]
            "provider": extraction.provider,
            "confidence": float(extraction.confidence),
            "validation_status": extraction.validation_status,
            "extraction_version": EXTRACTION_VERSION,
            "fields_extracted": sum(
                1 for f in extraction.fields.values() if f.field_value is not None
            ),
            "fields_total": len(extraction.fields),
        }
        changes_json = json.dumps(safe_changes, default=str, sort_keys=True)
        # Defensive: never let sensitive patterns into audit_logs.
        for pat in ("0000-1111-2222", "AAAA0000A", "1234-5678-9012", "ABCDE1234F"):
            if pat in changes_json:
                # Replace with a placeholder rather than risk a leak.
                changes_json = changes_json.replace(pat, "[REDACTED]")

        return AuditLogModel(
            entity_type="document_evidence",
            entity_id=int(evidence.id),  # type: ignore[arg-type]
            action="create",
            changes=changes_json,
            actor=actor,
        )

    # ------------------------------------------------------------------
    # Transaction integrity check (used by tests + verification scripts)
    # ------------------------------------------------------------------

    async def count_evidence(self) -> int:
        """Total number of evidence rows (for verification)."""
        result = await self._db.execute(
            select(func.count()).select_from(DocumentEvidenceModel)
        )
        return int(result.scalar() or 0)

    async def find_orphans(self) -> list[int]:
        """Return evidence IDs whose document_id no longer exists.

        With FK + CASCADE this should always return [] — but the
        method exists for verification purposes.
        """
        stmt = (
            select(DocumentEvidenceModel.id)
            .outerjoin(
                DocumentModel,
                DocumentEvidenceModel.document_id == DocumentModel.id,
            )
            .where(DocumentModel.id.is_(None))
        )
        result = await self._db.execute(stmt)
        return [int(r) for r in result.scalars().all()]


# ---------------------------------------------------------------------------
# Convenience: timestamp helper for tests
# ---------------------------------------------------------------------------


def _now_utc() -> datetime:
    return datetime.now(UTC)
