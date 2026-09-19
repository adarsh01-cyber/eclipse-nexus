"""Layer 5 / Step 5 — Real PostgreSQL verification.

Verifies that evidence quality retrieval:
- Works against the real PostgreSQL DB.
- Does NOT mutate any DB state.
- Does NOT create RiskAssessment / Alert / audit_log rows.
- Does NOT change parcels.risk_score or statutory_recommendation.

Flow:
  1. Persist extraction for document 1 (creates 1 evidence + 1 audit_log)
  2. GET latest quality for document 1
  3. GET quality by evidence_id
  4. GET parcel-level quality summary
  5. Verify NO new risk_assessments, alerts, audit_logs (beyond the 1 from step 1)
  6. Verify parcels.risk_score unchanged
  7. Cleanup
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
    print("Layer 5 / Step 5 — Evidence Quality PostgreSQL Verification")
    print("=" * 72)

    async with AsyncSessionLocal() as session:
        # --------------------------------------------------------------
        # Baseline (pre-quality-retrieval)
        # --------------------------------------------------------------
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
            text("SELECT statutory_recommendation FROM parcels WHERE parcel_id='PARC001'")
        )

        print("\n[1] Baseline (before any operations):")
        for k, v in before.items():
            print(f"    {k:20s} = {v}")
        print(f"    PARC001 risk_score             = {parc001_score_before}")
        print(f"    PARC001 statutory_rec (hash)   = {hash(parc001_rec_before)}")

        # --------------------------------------------------------------
        # Persist one extraction for document 1 (this is the only write)
        # --------------------------------------------------------------
        ps = EvidencePersistenceService(session)
        ev = await ps.persist_extraction(1)
        assert ev is not None
        print(f"\n[2] Persisted evidence v{ev.version} for doc 1 (id={ev.id})")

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
        print("\n[3] After persist (should be +1 evidence, +1 audit_log):")
        for k in before:
            delta = after_persist[k] - before[k]
            print(f"    {k:20s}  before={before[k]}  after={after_persist[k]}  delta={delta:+d}")

        # --------------------------------------------------------------
        # Quality retrieval #1: GET latest quality for document 1
        # --------------------------------------------------------------
        qs = EvidenceQualityService(session)
        snap = await qs.get_latest_quality(1)
        assert snap is not None
        print(f"\n[4] GET latest quality for doc 1:")
        print(f"    evidence_id      = {snap.evidence_id}")
        print(f"    version          = {snap.version}")
        print(f"    provider         = {snap.provider}")
        print(f"    confidence       = {snap.quality.confidence}")
        print(f"    validation       = {snap.quality.validation}")
        print(f"    field_compl      = {snap.quality.field_completeness}")
        print(f"    provenance_compl = {snap.quality.provenance_completeness}")
        print(f"    quality_status   = {snap.quality_status}")

        # --------------------------------------------------------------
        # Quality retrieval #2: GET quality by evidence_id (historical)
        # --------------------------------------------------------------
        snap2 = await qs.get_quality_by_evidence_id(int(ev.id))  # type: ignore[arg-type]
        assert snap2 is not None
        print(f"\n[5] GET quality by evidence_id={ev.id}:")
        print(f"    evidence_id      = {snap2.evidence_id}")
        print(f"    quality_status   = {snap2.quality_status}")
        assert snap2.evidence_id == snap.evidence_id

        # --------------------------------------------------------------
        # Quality retrieval #3: GET parcel-level quality summary
        # --------------------------------------------------------------
        summary = await qs.get_parcel_quality(1)
        assert summary is not None
        print(f"\n[6] GET parcel quality for parcel 1:")
        print(f"    total_documents          = {summary.total_documents}")
        print(f"    documents_with_evidence  = {summary.documents_with_evidence}")
        print(f"    documents_valid          = {summary.documents_valid}")
        print(f"    documents_invalid        = {summary.documents_invalid}")
        print(f"    documents_incomplete     = {summary.documents_incomplete}")
        print(f"    documents_uncertain      = {summary.documents_uncertain}")
        print(f"    average_confidence       = {summary.average_confidence}")
        print(f"    quality_status_counts    = {summary.quality_status_counts}")

        # --------------------------------------------------------------
        # Risk isolation check — counts must NOT have changed since persist
        # --------------------------------------------------------------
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
            text("SELECT statutory_recommendation FROM parcels WHERE parcel_id='PARC001'")
        )

        print("\n[7] Risk isolation (after quality retrieval):")
        for k in before:
            delta_persist = after_persist[k] - before[k]
            delta_quality = after_quality[k] - after_persist[k]
            mark = "✓" if delta_quality == 0 else "✗"
            print(
                f"    {mark} {k:20s}  before={before[k]}  after_persist={after_persist[k]}  "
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

        # --------------------------------------------------------------
        # Privacy scan — quality snapshot must not contain sensitive patterns
        # --------------------------------------------------------------
        leaks = []
        snap_blob = snap.model_dump_json()
        summary_blob = summary.model_dump_json()
        for pat in SENSITIVE:
            if pat in snap_blob:
                leaks.append(f"snapshot: {pat!r}")
            if pat in summary_blob:
                leaks.append(f"summary: {pat!r}")
        print(f"\n[8] Privacy scan: {'PASS' if not leaks else 'FAILED'}")
        if leaks:
            for l in leaks:
                print(f"    {l}")
        assert not leaks

        # --------------------------------------------------------------
        # Historical evidence remains intact (re-fetch by evidence_id)
        # --------------------------------------------------------------
        # Re-fetch the same evidence_id — quality must be identical
        snap3 = await qs.get_quality_by_evidence_id(int(ev.id))  # type: ignore[arg-type]
        assert snap3 is not None
        assert snap3.evidence_id == snap.evidence_id
        # Note: assessed_at will differ, but quality dimensions must match
        assert snap3.quality == snap.quality
        assert snap3.quality_status == snap.quality_status
        print(f"\n[9] Historical evidence independently assessable: PASS")

        # --------------------------------------------------------------
        # Cleanup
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
        print("\n[10] Cleanup: removed test evidence + audit_logs")

        # --------------------------------------------------------------
        # Final
        # --------------------------------------------------------------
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
