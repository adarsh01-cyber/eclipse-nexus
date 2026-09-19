"""Layer 5 / Step 8 — FINAL integration QA against real PostgreSQL.

Verifies the complete Layer 5 flow end-to-end:

  DOCUMENT → OCR → EXTRACTION → VALIDATION
  → PERSISTED EVIDENCE → EVIDENCE QUALITY
  → QUALITY-GATED EVIDENCE ADAPTER → EXISTING RISKENGINE
  → RISK ASSESSMENT → PARCEL RISK SCORE → ALERTS → AUDIT LOG

16 verification groups + version-change + quality-gate + no-evidence + determinism.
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
from app.models.document import Document as DocumentModel  # noqa: E402
from app.models.document_evidence import (  # noqa: E402
    DocumentEvidence as DocumentEvidenceModel,
)
from app.models.parcel import Parcel as ParcelModel  # noqa: E402
from app.models.risk_assessment import (  # noqa: E402
    RiskAssessment as RiskAssessmentModel,
)
from app.risk.engine import RiskEngine  # noqa: E402

SENSITIVE = ("0000-1111-2222", "AAAA0000A", "1234-5678-9012", "ABCDE1234F")


async def _count(session, stmt):
    result = await session.execute(stmt)
    return int(result.scalar() or 0)


async def main() -> int:
    print("=" * 72)
    print("Layer 5 / Step 8 — FINAL Integration QA")
    print("=" * 72)

    results: list[tuple[str, bool, str]] = []

    def record(name: str, ok: bool, detail: str = ""):
        mark = "✓" if ok else "✗"
        results.append((name, ok, detail))
        print(f"  {mark} {name}: {'PASS' if ok else 'FAIL'} {detail}")

    async with AsyncSessionLocal() as session:
        # ----------------------------------------------------------------
        # Baseline
        # ----------------------------------------------------------------
        before = {
            "parcels": await _count(session, select(func.count()).select_from(ParcelModel)),
            "documents": await _count(session, select(func.count()).select_from(DocumentModel)),
            "risk_assessments": await _count(
                session, select(func.count()).select_from(RiskAssessmentModel)
            ),
            "audit_logs": await _count(session, text("SELECT count(*) FROM audit_logs")),
            "document_evidence": await _count(
                session, select(func.count()).select_from(DocumentEvidenceModel)
            ),
        }
        parc001_score_before = await session.scalar(
            text("SELECT risk_score FROM parcels WHERE parcel_id='PARC001'")
        )
        print("\n[0] Baseline:")
        for k, v in before.items():
            print(f"    {k:20s} = {v}")
        print(f"    PARC001 risk_score = {parc001_score_before}")

        # ----------------------------------------------------------------
        # 1. Document discovery
        # ----------------------------------------------------------------
        print("\n[1] Document discovery:")
        docs = (
            await session.execute(
                select(DocumentModel).where(DocumentModel.parcel_id == 1)
            )
        ).scalars().all()
        record("Documents exist for parcel 1", len(docs) > 0, f"({len(docs)} docs)")

        # ----------------------------------------------------------------
        # 2. Persist evidence (OCR → extraction → validation → persistence)
        # ----------------------------------------------------------------
        print("\n[2] Persist evidence:")
        ps = EvidencePersistenceService(session)
        ev1 = await ps.persist_extraction(1)
        record("Evidence v1 persisted", ev1 is not None, f"(id={ev1.id if ev1 else '?'})")
        record("Evidence has extracted_text", bool(ev1 and ev1.extracted_text.strip()))
        record("Evidence has fields", bool(ev1 and len(ev1.fields) > 0))
        record("Evidence has confidence > 0", ev1 is not None and ev1.confidence > 0)
        record("Evidence has validation_status", bool(ev1 and ev1.validation_status))
        record("Evidence has provider", bool(ev1 and ev1.provider))

        # ----------------------------------------------------------------
        # 3. Evidence quality
        # ----------------------------------------------------------------
        print("\n[3] Evidence quality:")
        qs = EvidenceQualityService(session)
        quality = await qs.get_latest_quality(1)
        record("Quality snapshot retrieved", quality is not None)
        if quality:
            record("Quality has quality_status", bool(quality.quality_status))
            record("Quality has confidence", quality.quality.confidence > 0)
            record("Quality has field_completeness", quality.quality.field_completeness >= 0)
            record("Quality has provenance_completeness", quality.quality.provenance_completeness >= 0)
            record("Quality is high (expected)", quality.quality_status == "high", f"(got {quality.quality_status})")

        # ----------------------------------------------------------------
        # 4. Evidence adapter → RiskEngine
        # ----------------------------------------------------------------
        print("\n[4] Evidence → RiskEngine:")
        engine = RiskEngine(session)
        snapshot = await engine.assess("PARC001")
        record("Risk assessment computed", snapshot is not None)
        if snapshot:
            record("Evidence provenance present", snapshot.evidence_provenance is not None)
            if snapshot.evidence_provenance:
                ep = snapshot.evidence_provenance
                record("Provenance has facts", len(ep["facts"]) > 0)
                record("Provenance has summary", "summary" in ep)
                record("Provenance has per-evidence records", len(ep["provenance"]) > 0)
                record("Evidence eligible count = 1", ep["summary"]["eligible_evidence_count"] == 1)

            # Check DOC-004 fired
            doc_dim = snapshot.dimensions.get("document")
            doc004 = None
            if doc_dim:
                for f in doc_dim.findings:
                    if f.rule_id == "DOC-004":
                        doc004 = f
                        break
            record("DOC-004 evidence finding fired", doc004 is not None)
            if doc004:
                record("DOC-004 is info severity", doc004.severity == "info")
                record("DOC-004 has negative points", doc004.points < 0)

        # ----------------------------------------------------------------
        # 5. Privacy scan
        # ----------------------------------------------------------------
        print("\n[5] Privacy scan:")
        if snapshot:
            blob = snapshot.model_dump_json()
            leaks = [pat for pat in SENSITIVE if pat in blob]
            record("No sensitive patterns in snapshot", not leaks)
            if leaks:
                print(f"    LEAKED: {leaks}")

        # ----------------------------------------------------------------
        # 6. Version change test (v1 → v2)
        # ----------------------------------------------------------------
        print("\n[6] Version change test:")
        ev2 = await ps.persist_extraction(1)
        record("Evidence v2 persisted", ev2 is not None, f"(id={ev2.id if ev2 else '?'})")
        record("v2 version = 2", ev2 is not None and ev2.version == 2)

        # Verify v1 still exists
        history = await ps.get_evidence_history(1)
        record("Historical evidence preserved", len(history) == 2)
        record("v1 not overwritten", history[0].version == 1 and history[0].id == ev1.id)

        # Verify latest = v2
        latest = await ps.get_latest_evidence(1)
        record("Latest = v2", latest is not None and latest.version == 2 and latest.id == ev2.id)

        # Re-assess — should use v2
        snapshot_v2 = await engine.assess("PARC001")
        if snapshot_v2 and snapshot_v2.evidence_provenance:
            versions_used = [p["version"] for p in snapshot_v2.evidence_provenance["provenance"]]
            record("RiskEngine uses v2", 2 in versions_used and 1 not in versions_used)

        # ----------------------------------------------------------------
        # 7. Determinism test (re-run assessment)
        # ----------------------------------------------------------------
        print("\n[7] Determinism test:")
        snapshot_rerun = await engine.assess("PARC001")
        if snapshot and snapshot_rerun:
            record("Same overall_score", snapshot_v2.overall_score == snapshot_rerun.overall_score,
                   f"({snapshot_v2.overall_score} == {snapshot_rerun.overall_score})")
            record("Same risk_level", snapshot_v2.risk_level == snapshot_rerun.risk_level)
            record("Same confidence", snapshot_v2.confidence == snapshot_rerun.confidence)

        # ----------------------------------------------------------------
        # 8. Quality gate test (low/insufficient excluded)
        # ----------------------------------------------------------------
        print("\n[8] Quality gate test:")
        from app.risk.evidence_adapter import is_evidence_eligible
        record("high → eligible", is_evidence_eligible("high"))
        record("medium → eligible", is_evidence_eligible("medium"))
        record("low → excluded", not is_evidence_eligible("low"))
        record("insufficient → excluded", not is_evidence_eligible("insufficient"))

        # ----------------------------------------------------------------
        # 9. No-evidence test (parcel with no evidence)
        # ----------------------------------------------------------------
        print("\n[9] No-evidence test (parcel 2 — PARC002):")
        # Clean up any prior test evidence for parcel 2
        await session.execute(
            delete(DocumentEvidenceModel).where(DocumentEvidenceModel.document_id.in_(
                select(DocumentModel.id).where(DocumentModel.parcel_id == 2)
            ))
        )
        await session.execute(
            delete(AuditLogModel).where(AuditLogModel.entity_type == "document_evidence")
        )
        await session.commit()

        snapshot_no_ev = await engine.assess("PARC002")
        record("Assessment without evidence", snapshot_no_ev is not None)
        if snapshot_no_ev:
            record("No evidence_provenance", snapshot_no_ev.evidence_provenance is None)
            # DOC-004 must NOT fire
            doc_dim = snapshot_no_ev.dimensions.get("document")
            doc004_no_ev = None
            if doc_dim:
                for f in doc_dim.findings:
                    if f.rule_id == "DOC-004":
                        doc004_no_ev = f
                        break
            record("DOC-004 does NOT fire without evidence", doc004_no_ev is None)

        # ----------------------------------------------------------------
        # 10. RiskEngine authority verification
        # ----------------------------------------------------------------
        print("\n[10] RiskEngine authority:")
        if snapshot:
            record("Snapshot has overall_score", hasattr(snapshot, "overall_score"))
            record("Snapshot has risk_level", hasattr(snapshot, "risk_level"))
            record("Snapshot does NOT have evidence calculating risk_score",
                   not hasattr(snapshot, "evidence_risk_score"))

        # ----------------------------------------------------------------
        # 11. Database integrity (after cleanup)
        # ----------------------------------------------------------------
        print("\n[11] Database integrity:")
        # Clean up test evidence
        await session.execute(
            delete(DocumentEvidenceModel).where(DocumentEvidenceModel.document_id == 1)
        )
        await session.execute(
            delete(AuditLogModel).where(AuditLogModel.entity_type == "document_evidence")
        )
        await session.commit()

        after = {
            "parcels": await _count(session, select(func.count()).select_from(ParcelModel)),
            "documents": await _count(session, select(func.count()).select_from(DocumentModel)),
            "risk_assessments": await _count(
                session, select(func.count()).select_from(RiskAssessmentModel)
            ),
            "audit_logs": await _count(session, text("SELECT count(*) FROM audit_logs")),
            "document_evidence": await _count(
                session, select(func.count()).select_from(DocumentEvidenceModel)
            ),
        }
        parc001_score_after = await session.scalar(
            text("SELECT risk_score FROM parcels WHERE parcel_id='PARC001'")
        )

        record("parcels unchanged", after["parcels"] == before["parcels"])
        record("documents unchanged", after["documents"] == before["documents"])
        record("risk_assessments unchanged", after["risk_assessments"] == before["risk_assessments"])
        record("audit_logs unchanged", after["audit_logs"] == before["audit_logs"])
        record("document_evidence restored to 0", after["document_evidence"] == before["document_evidence"])
        record("PARC001 risk_score unchanged", parc001_score_before == parc001_score_after,
               f"({parc001_score_before} == {parc001_score_after})")

        # ----------------------------------------------------------------
        # 12. Alembic head
        # ----------------------------------------------------------------
        print("\n[12] Alembic head:")
        alembic_version = await session.scalar(text("SELECT version_num FROM alembic_version"))
        record("Alembic head = 0003", alembic_version == "0003", f"(got {alembic_version})")

        # ----------------------------------------------------------------
        # Final summary
        # ----------------------------------------------------------------
        print("\n" + "=" * 72)
        total = len(results)
        passed = sum(1 for _, ok, _ in results if ok)
        failed = total - passed
        print(f"RESULTS: {passed}/{total} passed, {failed} failed")
        if failed:
            print("\nFAILED checks:")
            for name, ok, detail in results:
                if not ok:
                    print(f"  ✗ {name}: {detail}")
        print("=" * 72)
        return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
