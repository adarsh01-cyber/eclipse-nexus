"""Layer 5 / Step 3 — Real PostgreSQL verification script.

Runs against the project's actual PostgreSQL/PostGIS instance.

Verifies:
  - migration succeeded
  - existing seeded data remains intact (parcels, documents, RAs, alerts, audit_logs)
  - evidence records persist (multi-version)
  - evidence can be retrieved (history + latest)
  - latest-evidence selection is deterministic
  - document → evidence relationship works
  - parcel → document → evidence relationship works
  - foreign keys work (cascade delete)
  - indexes/constraints work (unique version per document)
  - rollback behavior works (no orphans)
  - no orphan evidence exists
  - risk_assessments / alerts / parcels.risk_score remain unchanged
  - no sensitive values leak in audit_logs or evidence rows
"""

from __future__ import annotations

import asyncio
import sys

sys.path.insert(0, "/home/z/my-project/eclipse_nexus/backend")

from sqlalchemy import delete, func, select, text  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession  # noqa: E402

from app.db.session import AsyncSessionLocal  # noqa: E402
from app.intelligence.evidence_service import (  # noqa: E402
    EXTRACTION_VERSION,
    EvidencePersistenceService,
)
from app.models.audit_log import AuditLog as AuditLogModel  # noqa: E402
from app.models.document import Document as DocumentModel  # noqa: E402
from app.models.document_evidence import (  # noqa: E402
    DocumentEvidence as DocumentEvidenceModel,
)
from app.models.parcel import Parcel as ParcelModel  # noqa: E402

SENSITIVE_PATTERNS = ("0000-1111-2222", "AAAA0000A", "1234-5678-9012", "ABCDE1234F")


async def _count(session, stmt):
    result = await session.execute(stmt)
    return int(result.scalar() or 0)


async def main() -> int:
    print("=" * 72)
    print("Layer 5 / Step 3 — Real PostgreSQL Verification")
    print("=" * 72)

    async with AsyncSessionLocal() as session:
        # --------------------------------------------------------------
        # 1. Baseline counts (must remain unchanged by Step 3 itself)
        # --------------------------------------------------------------
        baseline = {
            "parcels": await _count(session, select(func.count()).select_from(ParcelModel)),
            "documents": await _count(session, select(func.count()).select_from(DocumentModel)),
            "risk_assessments": await _count(
                session, text("SELECT count(*) FROM risk_assessments")
            ),
            "alerts": await _count(session, text("SELECT count(*) FROM alerts")),
            "audit_logs": await _count(session, text("SELECT count(*) FROM audit_logs")),
            "document_evidence": await _count(
                session, select(func.count()).select_from(DocumentEvidenceModel)
            ),
        }
        parc001_score_before = await session.scalar(
            text("SELECT risk_score FROM parcels WHERE parcel_id='PARC001'")
        )

        print("\n[1] Baseline counts (must remain unchanged except document_evidence):")
        for k, v in baseline.items():
            print(f"    {k:20s} = {v}")
        print(f"    PARC001 risk_score = {parc001_score_before}")

        # --------------------------------------------------------------
        # 2. Schema verification — confirm document_evidence exists with
        #    the expected columns + indexes + constraints.
        # --------------------------------------------------------------
        cols = (await session.execute(
            text(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_name='document_evidence' ORDER BY ordinal_position"
            )
        )).scalars().all()
        print(f"\n[2] document_evidence columns ({len(cols)}):")
        for c in cols:
            print(f"    {c}")

        expected_cols = {
            "id", "document_id", "parcel_id", "version", "document_type",
            "extracted_text", "fields", "confidence", "validation_status",
            "validation_errors", "provider", "extraction_version",
            "extracted_at", "created_at", "updated_at",
        }
        assert set(cols) == expected_cols, f"column mismatch: {set(cols) ^ expected_cols}"

        # Verify unique constraint exists
        constraints = (await session.execute(
            text(
                "SELECT conname FROM pg_constraint WHERE conrelid='document_evidence'::regclass "
                "AND contype IN ('u','c','f') ORDER BY conname"
            )
        )).scalars().all()
        print(f"\n    Constraints: {constraints}")
        assert any("uq_document_evidence_document_version" in c for c in constraints)
        assert any("document_id_fkey" in c for c in constraints)
        assert any("parcel_id_fkey" in c for c in constraints)

        # --------------------------------------------------------------
        # 3. Persist extraction #1 for document 1
        # --------------------------------------------------------------
        service = EvidencePersistenceService(session)
        ev1 = await service.persist_extraction(1)
        assert ev1 is not None
        print(f"\n[3] Persisted evidence v{ev1.version} for document 1:")
        print(f"    evidence id       = {ev1.id}")
        print(f"    provider          = {ev1.provider}")
        print(f"    confidence        = {ev1.confidence}")
        print(f"    validation_status = {ev1.validation_status}")
        print(f"    fields count      = {len(ev1.fields)}")
        # Show first field with provenance
        for fname, fval in ev1.fields.items():
            print(f"      {fname:24s} = {fval.get('field_value')!r}")
            print(f"        confidence  = {fval.get('confidence')}")
            print(f"        source_text = {fval.get('source_text')!r}")
            print(f"        page        = {fval.get('page')}")
            break

        # --------------------------------------------------------------
        # 4. Persist extraction #2 — should create version 2
        # --------------------------------------------------------------
        ev2 = await service.persist_extraction(1)
        assert ev2 is not None
        assert ev2.version == 2
        assert ev2.id != ev1.id
        print(f"\n[4] Persisted evidence v{ev2.version} for document 1 (re-extraction):")
        print(f"    evidence id = {ev2.id} (different from v1: {ev2.id != ev1.id})")

        # --------------------------------------------------------------
        # 5. Get history — should have 2 versions, oldest-first
        # --------------------------------------------------------------
        history = await service.get_evidence_history(1)
        print(f"\n[5] History for document 1 ({len(history)} versions):")
        for h in history:
            print(
                f"    v{h.version}  id={h.id}  provider={h.provider}  "
                f"conf={h.confidence}  validation={h.validation_status}  "
                f"extracted_at={h.extracted_at}"
            )
        assert len(history) == 2
        assert [h.version for h in history] == [1, 2]

        # Verify historical evidence was NOT overwritten
        ev1_reload = next(h for h in history if h.version == 1)
        assert ev1_reload.id == ev1.id
        assert ev1_reload.extracted_text == ev1.extracted_text

        # --------------------------------------------------------------
        # 6. Get latest — should be version 2
        # --------------------------------------------------------------
        latest = await service.get_latest_evidence(1)
        assert latest is not None
        assert latest.version == 2
        assert latest.id == ev2.id
        print(f"\n[6] Latest evidence for document 1: v{latest.version}, id={latest.id}")

        # --------------------------------------------------------------
        # 7. Parcel evidence view — document 1 should have latest v2
        # --------------------------------------------------------------
        pairs = await service.get_parcel_evidence(1)
        print(f"\n[7] Parcel evidence view for parcel 1 ({len(pairs)} documents):")
        for doc, latest_ev in pairs:
            latest_ver = latest_ev.version if latest_ev else None
            print(
                f"    doc={doc.id}  type={doc.document_type:20s}  "
                f"latest_version={latest_ver}"
            )
        assert len(pairs) >= 1
        # Document 1 must have its latest evidence attached
        pair_doc1 = next((d, e) for d, e in pairs if d.id == 1)
        assert pair_doc1[1] is not None
        assert pair_doc1[1].version == 2

        # --------------------------------------------------------------
        # 8. AuditLog behavior
        # --------------------------------------------------------------
        audit_count = await _count(
            session,
            select(func.count())
            .select_from(AuditLogModel)
            .where(AuditLogModel.entity_type == "document_evidence"),
        )
        print(f"\n[8] AuditLog entries created: {audit_count}")
        assert audit_count == 2  # one per evidence row

        # Check the audit log content
        audit_rows = (await session.execute(
            select(AuditLogModel)
            .where(AuditLogModel.entity_type == "document_evidence")
            .order_by(AuditLogModel.id.desc())
        )).scalars().all()
        latest_audit = audit_rows[0]
        print(f"    Latest audit: id={latest_audit.id} entity_id={latest_audit.entity_id}")
        print(f"    changes = {latest_audit.changes[:200]}...")
        assert latest_audit.action == "create"
        assert latest_audit.actor == "intelligence_service"
        # MUST NOT contain extracted_text or field values
        assert "extracted_text" not in (latest_audit.changes or "")
        assert "TITLE DEED" not in (latest_audit.changes or "")
        assert "Aarav Sharma" not in (latest_audit.changes or "")

        # --------------------------------------------------------------
        # 9. Privacy scan — every evidence row + audit row
        # --------------------------------------------------------------
        all_evidence = (await session.execute(
            select(DocumentEvidenceModel)
        )).scalars().all()
        leaks = []
        for ev in all_evidence:
            blob = ev.extracted_text + " " + str(ev.fields) + " " + str(ev.validation_errors)
            for pat in SENSITIVE_PATTERNS:
                if pat in blob:
                    leaks.append(f"evidence {ev.id}: pattern {pat!r}")
        for audit in audit_rows:
            for pat in SENSITIVE_PATTERNS:
                if pat in (audit.changes or ""):
                    leaks.append(f"audit {audit.id}: pattern {pat!r}")
        print(f"\n[9] Privacy scan: {'PASS' if not leaks else 'FAILED'}")
        if leaks:
            for l in leaks:
                print(f"    {l}")
        assert not leaks

        # --------------------------------------------------------------
        # 10. Foreign-key integrity
        # --------------------------------------------------------------
        orphans = await service.find_orphans()
        print(f"\n[10] Orphan evidence (should be []): {orphans}")
        assert orphans == []

        # --------------------------------------------------------------
        # 11. Unique constraint verification — direct INSERT of
        #     duplicate (document_id, version) must fail
        # --------------------------------------------------------------
        from sqlalchemy.exc import IntegrityError as SAIntegrityError

        print(f"\n[11] Unique constraint test:")
        dup = DocumentEvidenceModel(
            document_id=1,
            parcel_id=1,
            version=1,  # already exists
            document_type="title_deed",
            extracted_text="dup",
            fields={},
            confidence=0.0,
            validation_status="uncertain",
            validation_errors=[],
            provider="mock",
            extraction_version=EXTRACTION_VERSION,
        )
        session.add(dup)
        try:
            await session.commit()
            print("    FAIL: duplicate version was allowed!")
            return 1
        except SAIntegrityError:
            print("    PASS: duplicate (document_id, version) rejected by UNIQUE constraint")
            await session.rollback()

        # --------------------------------------------------------------
        # 12. Cascade delete — deleting a document should cascade-delete
        #     its evidence.
        # --------------------------------------------------------------
        # Use a fresh document we create just for this test
        test_doc = DocumentModel(
            id=99999,
            parcel_id=1,
            document_type="title_deed",
            file_ref="s3://test/cascade.pdf",
            file_size=100,
            mime_type="application/pdf",
        )
        session.add(test_doc)
        await session.commit()

        # Persist evidence for it
        ev_test = await service.persist_extraction(99999)
        assert ev_test is not None
        ev_test_id = ev_test.id

        # Delete the document
        await session.execute(delete(DocumentModel).where(DocumentModel.id == 99999))
        await session.commit()

        # Evidence should be cascade-deleted
        ev_after = (await session.execute(
            select(DocumentEvidenceModel).where(DocumentEvidenceModel.id == ev_test_id)
        )).scalar_one_or_none()
        print(f"\n[12] Cascade delete: evidence after document deletion = {ev_after}")
        assert ev_after is None

        # --------------------------------------------------------------
        # 13. Rollback behavior — simulate an audit failure mid-persist
        # --------------------------------------------------------------
        print(f"\n[13] Rollback test:")
        original_init = AuditLogModel.__init__

        ev_count_before_rollback = await _count(
            session, select(func.count()).select_from(DocumentEvidenceModel)
        )

        def failing_init(self, *args, **kwargs):  # noqa: ANN001
            raise RuntimeError("simulated audit failure")

        AuditLogModel.__init__ = failing_init  # type: ignore[method-assign]
        try:
            try:
                await service.persist_extraction(1)
                print("    FAIL: no exception raised")
                return 1
            except RuntimeError:
                print("    PASS: RuntimeError raised as expected")
        finally:
            AuditLogModel.__init__ = original_init  # type: ignore[method-assign]

        # Verify no orphan evidence was left
        ev_count_after_rollback = await _count(
            session, select(func.count()).select_from(DocumentEvidenceModel)
        )
        print(
            f"    Evidence count before={ev_count_before_rollback}, "
            f"after={ev_count_after_rollback}"
        )
        assert ev_count_before_rollback == ev_count_after_rollback

        # --------------------------------------------------------------
        # 14. Cleanup — remove test evidence + audit logs to leave DB pristine
        # --------------------------------------------------------------
        await session.execute(
            delete(DocumentEvidenceModel).where(DocumentEvidenceModel.document_id == 1)
        )
        await session.execute(
            delete(AuditLogModel).where(
                AuditLogModel.entity_type == "document_evidence"
            )
        )
        await session.commit()
        print(f"\n[14] Cleanup: removed test evidence + audit_logs")

        # --------------------------------------------------------------
        # 15. Verify baseline unchanged
        # --------------------------------------------------------------
        after = {
            "parcels": await _count(session, select(func.count()).select_from(ParcelModel)),
            "documents": await _count(session, select(func.count()).select_from(DocumentModel)),
            "risk_assessments": await _count(
                session, text("SELECT count(*) FROM risk_assessments")
            ),
            "alerts": await _count(session, text("SELECT count(*) FROM alerts")),
            "audit_logs": await _count(session, text("SELECT count(*) FROM audit_logs")),
            "document_evidence": await _count(
                session, select(func.count()).select_from(DocumentEvidenceModel)
            ),
        }
        parc001_score_after = await session.scalar(
            text("SELECT risk_score FROM parcels WHERE parcel_id='PARC001'")
        )

        print(f"\n[15] Post-cleanup baseline (must match pre-Step-3):")
        for k, v in after.items():
            print(f"    {k:20s} = {v}")
        print(f"    PARC001 risk_score = {parc001_score_after}")

        ok = (
            after["parcels"] == baseline["parcels"]
            and after["documents"] == baseline["documents"]
            and after["risk_assessments"] == baseline["risk_assessments"]
            and after["alerts"] == baseline["alerts"]
            and after["audit_logs"] == baseline["audit_logs"]
            and after["document_evidence"] == 0
            and parc001_score_before == parc001_score_after
            and not leaks
        )
        print("\n" + "=" * 72)
        print(f"FINAL: {'PASS' if ok else 'BLOCKED'}")
        print("=" * 72)
        return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
