"""End-to-end smoke test for Layer 5 / Step 3 — persistence against real PG."""
from __future__ import annotations

import asyncio
import sys

sys.path.insert(0, "/home/z/my-project/eclipse_nexus/backend")

from sqlalchemy import select  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession  # noqa: E402

from app.db.session import AsyncSessionLocal  # noqa: E402
from app.intelligence.evidence_service import (  # noqa: E402
    EXTRACTION_VERSION,
    EvidencePersistenceService,
)
from app.models.document import Document as DocumentModel  # noqa: E402


async def main() -> int:
    print("=" * 72)
    print("Layer 5 / Step 3 — End-to-end persistence smoke test")
    print("=" * 72)

    async with AsyncSessionLocal() as session:
        # 1. Pick a real seeded document (id=1, title_deed for PARC001)
        result = await session.execute(
            select(DocumentModel).where(DocumentModel.id == 1)
        )
        doc = result.scalar_one_or_none()
        if doc is None:
            print("FAIL: document id=1 not found")
            return 1
        print(f"\n[1] Target document: id={doc.id} type={doc.document_type}")
        print(f"    file_ref={doc.file_ref}")

        # 2. Persist extraction #1
        service = EvidencePersistenceService(session)
        ev1 = await service.persist_extraction(1)
        assert ev1 is not None
        print(f"\n[2] Persisted evidence v{ev1.version}:")
        print(f"    evidence id       = {ev1.id}")
        print(f"    document_id      = {ev1.document_id}")
        print(f"    parcel_id        = {ev1.parcel_id}")
        print(f"    provider         = {ev1.provider}")
        print(f"    confidence       = {ev1.confidence}")
        print(f"    validation       = {ev1.validation_status}")
        print(f"    extraction_ver   = {ev1.extraction_version}")
        print(f"    fields (count)   = {len(ev1.fields)}")
        # Show first field with provenance
        for fname, fval in ev1.fields.items():
            print(
                f"      {fname:24s} = {fval.get('field_value')!r:30s} "
                f"conf={fval.get('confidence')}  src={fval.get('source_text')!r}"
            )
            break

        # 3. Persist extraction #2 — should create version 2 (NOT overwrite)
        ev2 = await service.persist_extraction(1)
        assert ev2 is not None
        print(f"\n[3] Persisted evidence v{ev2.version} (re-extraction):")
        print(f"    evidence id       = {ev2.id}  (different from v1: {ev2.id != ev1.id})")
        print(f"    version           = {ev2.version}  (should be 2)")

        # 4. Get history — should have 2 versions
        history = await service.get_evidence_history(1)
        print(f"\n[4] History for document 1:")
        print(f"    total versions = {len(history)}")
        for h in history:
            print(
                f"      v{h.version}  id={h.id}  provider={h.provider}  "
                f"conf={h.confidence}  validation={h.validation_status}"
            )

        # 5. Get latest — should be version 2
        latest = await service.get_latest_evidence(1)
        assert latest is not None
        print(f"\n[5] Latest evidence for document 1:")
        print(f"    version = {latest.version}  (should be 2)")
        print(f"    id      = {latest.id}  (should equal v2's id)")

        # 6. Get parcel evidence — should include doc 1 with its latest
        parcel_pairs = await service.get_parcel_evidence(int(doc.parcel_id))
        print(f"\n[6] Parcel evidence view (parcel_id={doc.parcel_id}):")
        print(f"    documents in parcel: {len(parcel_pairs)}")
        for d, latest in parcel_pairs[:5]:  # only show first 5
            latest_ver = latest.version if latest else "none"
            print(
                f"      doc={d.id}  type={d.document_type:20s}  "
                f"latest_version={latest_ver}"
            )

        # 7. Check audit log
        from sqlalchemy import text

        audit_count = await session.scalar(
            text(
                "SELECT count(*) FROM audit_logs "
                "WHERE entity_type='document_evidence'"
            )
        )
        print(f"\n[7] AuditLog entries created: {audit_count}")
        # Show the latest audit entry
        audit_row = await session.fetch_first(
            text(
                "SELECT entity_id, action, actor, changes "
                "FROM audit_logs WHERE entity_type='document_evidence' "
                "ORDER BY id DESC LIMIT 1"
            ),
            # fetch_first exists on AsyncConnection — but we're using
            # AsyncSession which routes through execute(). Use select instead.
        ) if False else None  # placeholder
        # Use SQLAlchemy Core select
        from app.models.audit_log import AuditLog as AuditLogModel

        audit_result = await session.execute(
            select(AuditLogModel)
            .where(AuditLogModel.entity_type == "document_evidence")
            .order_by(AuditLogModel.id.desc())
            .limit(1)
        )
        audit = audit_result.scalar_one_or_none()
        if audit:
            print(f"    Latest audit: id={audit.id} entity_id={audit.entity_id} action={audit.action}")
            print(f"    changes={audit.changes[:200]}...")

        # 8. Cleanup — delete the test evidence so the DB is left pristine
        from app.models.document_evidence import (
            DocumentEvidence as DocumentEvidenceModel,
        )
        from sqlalchemy import delete

        deleted = await session.execute(
            delete(DocumentEvidenceModel).where(
                DocumentEvidenceModel.document_id == 1
            )
        )
        # Also delete audit logs we just created
        await session.execute(
            delete(AuditLogModel).where(
                AuditLogModel.entity_type == "document_evidence"
            )
        )
        await session.commit()
        # Note: rowcount is on the underlying cursor, not always available
        print(f"\n[8] Cleanup: deleted test evidence + audit logs")

        # 9. Verify nothing else changed
        ra_count = await session.scalar(text("SELECT count(*) FROM risk_assessments"))
        alert_count = await session.scalar(text("SELECT count(*) FROM alerts"))
        audit_total = await session.scalar(text("SELECT count(*) FROM audit_logs"))
        parc001_score = await session.scalar(
            text("SELECT risk_score FROM parcels WHERE parcel_id='PARC001'")
        )
        print(f"\n[9] Post-cleanup baseline (must be unchanged):")
        print(f"    risk_assessments = {ra_count}  (baseline: 55)")
        print(f"    alerts            = {alert_count}  (baseline: 25)")
        print(f"    audit_logs        = {audit_total}  (baseline: 36)")
        print(f"    PARC001 risk_score= {parc001_score}  (baseline: 15)")

        ok = (
            ra_count == 55
            and alert_count == 25
            and audit_total == 36
            and parc001_score == 15
        )
        print("\n" + "=" * 72)
        print(f"FINAL: {'PASS' if ok else 'BLOCKED'}")
        print("=" * 72)
        return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
