"""Layer 5 / Step 6 — Frontend-integration PostgreSQL verification.

Verifies that UI quality operations (GET quality endpoints) do NOT
modify any DB state. The only write allowed is the existing
"Extract & Save Evidence" POST.

UI operations simulated:
  1. GET /parcels/{id}/evidence/quality         (parcel quality summary)
  2. GET /documents/{id}/evidence/latest/quality (latest quality)
  3. GET /documents/{id}/evidence/{evidence_id}/quality (by evidence_id)
  4. POST /documents/{id}/evidence              (Extract & Save — the only write)

Before/after each operation, verify:
  - risk_assessments count unchanged
  - alerts count unchanged
  - audit_logs count (only the +1 from POST)
  - parcels.risk_score unchanged
  - parcels.statutory_recommendation unchanged
"""

from __future__ import annotations

import asyncio
import sys

sys.path.insert(0, "/home/z/my-project/eclipse_nexus/backend")

from sqlalchemy import delete, func, select, text  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession  # noqa: E402

from app.db.session import AsyncSessionLocal  # noqa: E402
from app.intelligence.evidence_quality_service import EvidenceQualityService  # noqa: E402
from app.intelligence.evidence_service import (  # noqa: E402
    EvidencePersistenceService,
)
from app.models.audit_log import AuditLog as AuditLogModel  # noqa: E402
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
    print("Layer 5 / Step 6 — Frontend Quality UI PostgreSQL Verification")
    print("=" * 72)

    async with AsyncSessionLocal() as session:
        # ----------------------------------------------------------------
        # Baseline
        # ----------------------------------------------------------------
        before = {
            "parcels": await _count(session, select(func.count()).select_from(ParcelModel)),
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
        parc001_rec_before = await session.scalar(
            text(
                "SELECT statutory_recommendation FROM parcels WHERE parcel_id='PARC001'"
            )
        )

        print("\n[1] Baseline (pre-quality-UI-ops):")
        for k, v in before.items():
            print(f"    {k:20s} = {v}")
        print(f"    PARC001 risk_score             = {parc001_score_before}")
        print(f"    PARC001 statutory_rec (hash)   = {hash(parc001_rec_before)}")

        # ----------------------------------------------------------------
        # Persist one extraction (the ONLY write operation)
        # ----------------------------------------------------------------
        ps = EvidencePersistenceService(session)
        ev = await ps.persist_extraction(1)
        assert ev is not None
        print(f"\n[2] POST /documents/1/evidence → created evidence v{ev.version} (id={ev.id})")

        after_persist = {
            "parcels": await _count(session, select(func.count()).select_from(ParcelModel)),
            "risk_assessments": await _count(
                session, text("SELECT count(*) FROM risk_assessments")
            ),
            "alerts": await _count(session, text("SELECT count(*) FROM alerts")),
            "audit_logs": await _count(session, text("SELECT count(*) FROM audit_logs")),
            "document_evidence": await _count(
                session, select(func.count()).select_from(DocumentEvidenceModel)
            ),
        }
        print("\n[3] After POST (should be +1 evidence, +1 audit_log):")
        for k in before:
            delta = after_persist[k] - before[k]
            mark = "✓" if (
                k == "document_evidence" and delta == 1
                or k == "audit_logs" and delta == 1
                or k not in ("document_evidence", "audit_logs") and delta == 0
            ) else "✗"
            print(f"    {mark} {k:20s}  before={before[k]}  after={after_persist[k]}  delta={delta:+d}")

        # ----------------------------------------------------------------
        # UI Quality Operation 1: GET parcel quality summary
        # ----------------------------------------------------------------
        qs = EvidenceQualityService(session)
        summary = await qs.get_parcel_quality(1)
        assert summary is not None
        print(f"\n[4] GET /parcels/1/evidence/quality →")
        print(f"    total_documents          = {summary.total_documents}")
        print(f"    documents_with_evidence  = {summary.documents_with_evidence}")
        print(f"    documents_valid          = {summary.documents_valid}")
        print(f"    documents_invalid        = {summary.documents_invalid}")
        print(f"    average_confidence       = {summary.average_confidence}")
        print(f"    quality_status_counts    = {summary.quality_status_counts}")

        # ----------------------------------------------------------------
        # UI Quality Operation 2: GET latest quality for document 1
        # ----------------------------------------------------------------
        snap = await qs.get_latest_quality(1)
        assert snap is not None
        print(f"\n[5] GET /documents/1/evidence/latest/quality →")
        print(f"    evidence_id      = {snap.evidence_id}")
        print(f"    version          = {snap.version}")
        print(f"    quality_status   = {snap.quality_status}")
        print(f"    confidence       = {snap.quality.confidence}")
        print(f"    field_compl      = {snap.quality.field_completeness}")
        print(f"    provenance_compl = {snap.quality.provenance_completeness}")
        print(f"    assessed_at      = {snap.assessed_at}")

        # ----------------------------------------------------------------
        # UI Quality Operation 3: GET quality by evidence_id (historical)
        # ----------------------------------------------------------------
        snap2 = await qs.get_quality_by_evidence_id(int(ev.id))  # type: ignore[arg-type]
        assert snap2 is not None
        print(f"\n[6] GET /documents/1/evidence/{ev.id}/quality →")
        print(f"    evidence_id      = {snap2.evidence_id}")
        print(f"    quality_status   = {snap2.quality_status}")

        # ----------------------------------------------------------------
        # Privacy scan — quality snapshot must not contain sensitive patterns
        # ----------------------------------------------------------------
        leaks = []
        snap_blob = snap.model_dump_json()
        summary_blob = summary.model_dump_json()
        for pat in SENSITIVE:
            if pat in snap_blob:
                leaks.append(f"snapshot: {pat!r}")
            if pat in summary_blob:
                leaks.append(f"summary: {pat!r}")
        print(f"\n[7] Privacy scan: {'PASS' if not leaks else 'FAILED'}")
        if leaks:
            for l in leaks:
                print(f"    {l}")
        assert not leaks

        # ----------------------------------------------------------------
        # Risk isolation check — counts must NOT have changed since persist
        # ----------------------------------------------------------------
        after_quality = {
            "parcels": await _count(session, select(func.count()).select_from(ParcelModel)),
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
        parc001_rec_after = await session.scalar(
            text(
                "SELECT statutory_recommendation FROM parcels WHERE parcel_id='PARC001'"
            )
        )

        print("\n[8] Risk isolation (after quality UI ops):")
        for k in before:
            delta_quality = after_quality[k] - after_persist[k]
            mark = "✓" if delta_quality == 0 else "✗"
            print(
                f"    {mark} {k:20s}  after_persist={after_persist[k]}  "
                f"after_quality={after_quality[k]}  quality_delta={delta_quality:+d}"
            )
        print(
            f"    PARC001 risk_score: before={parc001_score_before}  "
            f"after={parc001_score_after}"
        )
        print(
            f"    PARC001 statutory:  before_hash={hash(parc001_rec_before)}  "
            f"after_hash={hash(parc001_rec_after)}"
        )

        # ----------------------------------------------------------------
        # Cleanup
        # ----------------------------------------------------------------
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

        # ----------------------------------------------------------------
        # Final
        # ----------------------------------------------------------------
        ok = (
            after_quality["parcels"] == after_persist["parcels"]
            and after_quality["risk_assessments"] == after_persist["risk_assessments"]
            and after_quality["alerts"] == after_persist["alerts"]
            and after_quality["audit_logs"] == after_persist["audit_logs"]
            and after_quality["document_evidence"] == after_persist["document_evidence"]
            and parc001_score_before == parc001_score_after
            and parc001_rec_before == parc001_rec_after
            and not leaks
        )
        print("\n" + "=" * 72)
        print(f"FINAL: {'PASS' if ok else 'BLOCKED'}")
        print("=" * 72)
        return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
