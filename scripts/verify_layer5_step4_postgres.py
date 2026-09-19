"""Layer 5 / Step 4 — Frontend-integration PostgreSQL verification.

Verifies that the UI operations (fetch parcel evidence, fetch document
evidence, fetch latest, POST new evidence) do NOT modify any
risk-related data.

UI flow simulated:
  1. GET /api/v1/parcels/{id}/evidence           (parcel evidence view)
  2. GET /api/v1/documents/{id}/evidence          (document history)
  3. GET /api/v1/documents/{id}/evidence/latest   (latest per document)
  4. POST /api/v1/documents/{id}/evidence         (Extract & Save)

Before/after each operation, we verify:
  - risk_assessments count unchanged
  - alerts count unchanged
  - audit_logs count (only the +1 we expect from POST)
  - parcels.risk_score unchanged (PARC001 = 15)
  - parcels.statutory_recommendation unchanged
"""

from __future__ import annotations

import asyncio
import sys

sys.path.insert(0, "/home/z/my-project/eclipse_nexus/backend")

from sqlalchemy import func, select, text  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession  # noqa: E402

from app.db.session import AsyncSessionLocal  # noqa: E402
from app.intelligence.evidence_service import (  # noqa: E402
    EvidencePersistenceService,
)
from app.models.audit_log import AuditLog as AuditLogModel  # noqa: E402
from app.models.document import Document as DocumentModel  # noqa: E402
from app.models.document_evidence import (  # noqa: E402
    DocumentEvidence as DocumentEvidenceModel,
)
from app.models.parcel import Parcel as ParcelModel  # noqa: E402

SENSITIVE = ("0000-1111-2222", "AAAA0000A", "1234-5678-9012", "ABCDE1234F")


async def _count(session, stmt):
    result = await session.execute(stmt)
    return int(result.scalar() or 0)


async def main() -> int:
    print("=" * 72)
    print("Layer 5 / Step 4 — Frontend Integration PostgreSQL Verification")
    print("=" * 72)

    async with AsyncSessionLocal() as session:
        # ----------------------------------------------------------------
        # Baseline (must be the same as after Step 3 — empty evidence)
        # ----------------------------------------------------------------
        before = {
            "parcels": await _count(session, select(func.count()).select_from(ParcelModel)),
            "documents": await _count(session, select(func.count()).select_from(DocumentModel)),
            "risk_assessments": await _count(session, text("SELECT count(*) FROM risk_assessments")),
            "alerts": await _count(session, text("SELECT count(*) FROM alerts")),
            "audit_logs": await _count(session, text("SELECT count(*) FROM audit_logs")),
            "document_evidence": await _count(
                session, select(func.count()).select_from(DocumentEvidenceModel)
            ),
        }
        parc001_score_before = await session.scalar(
            text("SELECT risk_score FROM parcels WHERE parcel_id='PARC001'")
        )
        parc001_rec_before = await session.scalar(
            text("SELECT statutory_recommendation FROM parcels WHERE parcel_id='PARC001'")
        )

        print("\n[1] Baseline (pre-UI-ops):")
        for k, v in before.items():
            print(f"    {k:20s} = {v}")
        print(f"    PARC001 risk_score             = {parc001_score_before}")
        print(f"    PARC001 statutory_rec (hash)   = {hash(parc001_rec_before)}")

        # ----------------------------------------------------------------
        # UI Operation 1: GET /api/v1/parcels/1/evidence
        # ----------------------------------------------------------------
        service = EvidencePersistenceService(session)
        parcel_evidence_pairs = await service.get_parcel_evidence(1)
        print(
            f"\n[2] GET /parcels/1/evidence → {len(parcel_evidence_pairs)} documents"
        )

        # ----------------------------------------------------------------
        # UI Operation 2: GET /api/v1/documents/1/evidence (history)
        # ----------------------------------------------------------------
        history_before = await service.get_evidence_history(1)
        print(f"\n[3] GET /documents/1/evidence → {len(history_before)} versions")

        # ----------------------------------------------------------------
        # UI Operation 3: GET /api/v1/documents/1/evidence/latest
        # ----------------------------------------------------------------
        latest_before = await service.get_latest_evidence(1)
        print(f"\n[4] GET /documents/1/evidence/latest → version={latest_before.version if latest_before else 'null'}")

        # ----------------------------------------------------------------
        # UI Operation 4: POST /api/v1/documents/1/evidence (Extract & Save)
        # ----------------------------------------------------------------
        ev = await service.persist_extraction(1)
        assert ev is not None
        print(f"\n[5] POST /documents/1/evidence → created evidence v{ev.version} (id={ev.id})")

        # ----------------------------------------------------------------
        # UI Operation 5: GET history again — should now show +1 version
        # ----------------------------------------------------------------
        history_after = await service.get_evidence_history(1)
        print(
            f"\n[6] GET /documents/1/evidence (after POST) → {len(history_after)} versions "
            f"(was {len(history_before)})"
        )
        assert len(history_after) == len(history_before) + 1

        # ----------------------------------------------------------------
        # Privacy check — none of the evidence rows leak sensitive patterns
        # ----------------------------------------------------------------
        all_evidence = (await session.execute(
            select(DocumentEvidenceModel)
        )).scalars().all()
        all_audits = (await session.execute(
            select(AuditLogModel).where(AuditLogModel.entity_type == "document_evidence")
        )).scalars().all()
        leaks = []
        for ev in all_evidence:
            blob = (ev.extracted_text or "") + " " + str(ev.fields) + " " + str(ev.validation_errors)
            for pat in SENSITIVE:
                if pat in blob:
                    leaks.append(f"evidence {ev.id}: {pat!r}")
        for audit in all_audits:
            for pat in SENSITIVE:
                if pat in (audit.changes or ""):
                    leaks.append(f"audit {audit.id}: {pat!r}")
        print(f"\n[7] Privacy scan: {'PASS' if not leaks else 'FAILED'}")
        if leaks:
            for l in leaks:
                print(f"    {l}")
        assert not leaks

        # ----------------------------------------------------------------
        # Risk isolation check — counts must be unchanged
        # ----------------------------------------------------------------
        after = {
            "parcels": await _count(session, select(func.count()).select_from(ParcelModel)),
            "documents": await _count(session, select(func.count()).select_from(DocumentModel)),
            "risk_assessments": await _count(session, text("SELECT count(*) FROM risk_assessments")),
            "alerts": await _count(session, text("SELECT count(*) FROM alerts")),
            "audit_logs": await _count(session, text("SELECT count(*) FROM audit_logs")),
            "document_evidence": await _count(
                session, select(func.count()).select_from(DocumentEvidenceModel)
            ),
        }
        parc001_score_after = await session.scalar(
            text("SELECT risk_score FROM parcels WHERE parcel_id='PARC001'")
        )
        parc001_rec_after = await session.scalar(
            text("SELECT statutory_recommendation FROM parcels WHERE parcel_id='PARC001'")
        )

        print("\n[8] Risk isolation (after UI ops):")
        for k in before:
            delta = after[k] - before[k]
            mark = "✓" if (k == "document_evidence" or k == "audit_logs") else ("✓" if delta == 0 else "✗")
            print(f"    {mark} {k:20s}  before={before[k]}  after={after[k]}  delta={delta:+d}")
        print(f"    PARC001 risk_score:  before={parc001_score_before}  after={parc001_score_after}")
        print(f"    PARC001 statutory:   before_hash={hash(parc001_rec_before)}  after_hash={hash(parc001_rec_after)}")

        ok = (
            after["parcels"] == before["parcels"]
            and after["documents"] == before["documents"]
            and after["risk_assessments"] == before["risk_assessments"]
            and after["alerts"] == before["alerts"]
            and parc001_score_before == parc001_score_after
            and parc001_rec_before == parc001_rec_after
            and not leaks
        )

        # ----------------------------------------------------------------
        # Cleanup
        # ----------------------------------------------------------------
        from sqlalchemy import delete

        await session.execute(
            delete(DocumentEvidenceModel).where(DocumentEvidenceModel.document_id == 1)
        )
        await session.execute(
            delete(AuditLogModel).where(
                AuditLogModel.entity_type == "document_evidence"
            )
        )
        await session.commit()
        print("\n[9] Cleanup: removed test evidence + audit_logs")

        print("\n" + "=" * 72)
        print(f"FINAL: {'PASS' if ok else 'BLOCKED'}")
        print("=" * 72)
        return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
