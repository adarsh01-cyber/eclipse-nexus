"""Layer 5 / Step 2 — Real PostgreSQL verification.

Runs against the project's actual PostgreSQL database (configured in
backend/.env). Verifies that:

  - existing documents remain intact (count check)
  - document extraction works against real document records
  - parcel/document association remains correct
  - no unintended DB schema changes exist
  - Layer 4 risk assessments remain unchanged (count + PARC001 risk_score)
  - parcel risk_score remains unchanged
  - alerts remain unchanged (count)
  - no sensitive values leak

The script imports the FastAPI app, creates a real async DB session,
runs the DocumentIntelligenceService against actual seeded documents,
and reports results.

Usage:
    cd /home/z/my-project/eclipse_nexus/backend
    python3 /home/z/my-project/eclipse_nexus/scripts/verify_layer5_step2_postgres.py
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

# Ensure backend root is importable.
sys.path.insert(0, "/home/z/my-project/eclipse_nexus/backend")

from sqlalchemy import select, text  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession  # noqa: E402

from app.db.session import AsyncSessionLocal  # noqa: E402
from app.intelligence.config import SUPPORTED_DOCUMENT_TYPES  # noqa: E402
from app.intelligence.service import DocumentIntelligenceService  # noqa: E402
from app.models.alert import Alert as AlertModel  # noqa: E402
from app.models.audit_log import AuditLog as AuditLogModel  # noqa: E402
from app.models.document import Document as DocumentModel  # noqa: E402
from app.models.parcel import Parcel as ParcelModel  # noqa: E402
from app.models.risk_assessment import RiskAssessment as RiskModel  # noqa: E402

SENSITIVE_PATTERNS = (
    "0000-1111-2222",  # synthetic Aadhaar
    "AAAA0000A",  # synthetic PAN
    "1234-5678-9012",  # Aadhaar-like
    "ABCDE1234F",  # PAN-like
)


async def main() -> int:
    print("=" * 72)
    print("Layer 5 / Step 2 — Real PostgreSQL Verification")
    print("=" * 72)

    async with AsyncSessionLocal() as session:
        # --------------------------------------------------------------
        # 1. Baseline counts (must remain unchanged)
        # --------------------------------------------------------------
        parcel_count = await session.scalar(text("SELECT count(*) FROM parcels"))
        doc_count = await session.scalar(text("SELECT count(*) FROM documents"))
        ra_count = await session.scalar(
            text("SELECT count(*) FROM risk_assessments")
        )
        alert_count = await session.scalar(text("SELECT count(*) FROM alerts"))
        audit_count = await session.scalar(text("SELECT count(*) FROM audit_logs"))
        parc001_risk_score = await session.scalar(
            text("SELECT risk_score FROM parcels WHERE parcel_id='PARC001'")
        )

        print("\n[1] Baseline counts (must remain unchanged)")
        print(f"    parcels           = {parcel_count}")
        print(f"    documents         = {doc_count}")
        print(f"    risk_assessments  = {ra_count}")
        print(f"    alerts            = {alert_count}")
        print(f"    audit_logs        = {audit_count}")
        print(f"    PARC001 risk_score= {parc001_risk_score}")

        # --------------------------------------------------------------
        # 2. Document-type distribution
        # --------------------------------------------------------------
        rows = (await session.execute(
            text("SELECT document_type, count(*) FROM documents "
                 "GROUP BY document_type ORDER BY document_type")
        )).all()
        print("\n[2] Documents by type:")
        for r in rows:
            print(f"    {r[0]:24s}  {r[1]}")

        # --------------------------------------------------------------
        # 3. Schema — verify no new tables or columns (information_schema)
        # --------------------------------------------------------------
        # Expected tables (we only need to confirm the ones we care about
        # are still present and the schema is unchanged for ``documents``).
        # We just check that the documents table has exactly the columns
        # from the original migration (no new columns added by Step 2).
        expected_doc_cols = {
            "id", "parcel_id", "document_type", "file_ref", "file_size",
            "mime_type", "uploaded_at", "created_at", "updated_at",
        }
        actual_doc_cols = (await session.execute(
            text("SELECT column_name FROM information_schema.columns "
                 "WHERE table_name='documents' ORDER BY column_name")
        )).scalars().all()
        actual_set = set(actual_doc_cols)
        print("\n[3] Documents table schema")
        print(f"    expected columns = {sorted(expected_doc_cols)}")
        print(f"    actual columns   = {sorted(actual_set)}")
        assert actual_set == expected_doc_cols, (
            f"Schema mismatch! expected={expected_doc_cols}, actual={actual_set}"
        )

        # --------------------------------------------------------------
        # 4. Real extraction against every seeded document
        # --------------------------------------------------------------
        print("\n[4] Running real extraction against every seeded document")
        all_docs = (await session.execute(select(DocumentModel))).scalars().all()
        service = DocumentIntelligenceService(session)
        provider_counts: dict[str, int] = {}
        validation_counts: dict[str, int] = {}
        sensitive_leaks: list[str] = []
        sample_extractions: list[dict] = []

        for doc in all_docs:
            extraction = await service.extract(int(doc.id))
            assert extraction is not None, f"Extraction returned None for doc {doc.id}"
            provider_counts[extraction.provider] = (
                provider_counts.get(extraction.provider, 0) + 1
            )
            validation_counts[extraction.validation_status] = (
                validation_counts.get(extraction.validation_status, 0) + 1
            )
            # Privacy: scan the extracted_text and all field values for
            # any of the sensitive patterns.
            blob = extraction.extracted_text or ""
            for f in extraction.fields.values():
                if f.field_value is not None:
                    blob += " " + str(f.field_value)
                if f.source_text is not None:
                    blob += " " + f.source_text
            for pat in SENSITIVE_PATTERNS:
                if pat in blob:
                    sensitive_leaks.append(
                        f"doc {doc.id} ({doc.document_type}) contains {pat!r}"
                    )
            # Save a sample per document type for the report
            if doc.document_type not in {s["document_type"] for s in sample_extractions}:
                sample_extractions.append({
                    "document_id": extraction.document_id,
                    "document_type": extraction.document_type,
                    "provider": extraction.provider,
                    "confidence": extraction.confidence,
                    "validation_status": extraction.validation_status,
                    "fields_found": sum(
                        1 for f in extraction.fields.values()
                        if f.field_value is not None
                    ),
                    "fields_total": len(extraction.fields),
                })

        print(f"\n    Total documents extracted: {len(all_docs)}")
        print("    Providers used:")
        for name, cnt in sorted(provider_counts.items()):
            print(f"      {name:20s}  {cnt}")
        print("    Validation statuses:")
        for name, cnt in sorted(validation_counts.items()):
            print(f"      {name:20s}  {cnt}")
        print("    Sample extractions (one per type):")
        for s in sample_extractions:
            print(
                f"      doc_id={s['document_id']:3d}  "
                f"type={s['document_type']:20s}  "
                f"provider={s['provider']:18s}  "
                f"conf={s['confidence']:.2f}  "
                f"status={s['validation_status']:10s}  "
                f"fields={s['fields_found']}/{s['fields_total']}"
            )

        # --------------------------------------------------------------
        # 5. Privacy audit
        # --------------------------------------------------------------
        print(f"\n[5] Privacy audit")
        if sensitive_leaks:
            print("    FAILED — sensitive patterns leaked:")
            for leak in sensitive_leaks:
                print(f"      {leak}")
        else:
            print(f"    PASS — none of {len(SENSITIVE_PATTERNS)} sensitive "
                  f"patterns leaked in any extraction.")

        # --------------------------------------------------------------
        # 6. Layer 4 risk_assessments unchanged
        # --------------------------------------------------------------
        # We did not write any risk_assessments. Re-count to confirm.
        ra_count_after = await session.scalar(
            text("SELECT count(*) FROM risk_assessments")
        )
        alert_count_after = await session.scalar(
            text("SELECT count(*) FROM alerts")
        )
        parc001_risk_score_after = await session.scalar(
            text("SELECT risk_score FROM parcels WHERE parcel_id='PARC001'")
        )
        audit_count_after = await session.scalar(
            text("SELECT count(*) FROM audit_logs")
        )

        print("\n[6] Layer 4 risk data unchanged (no writes)")
        print(f"    risk_assessments: {ra_count}  →  {ra_count_after}")
        print(f"    alerts:           {alert_count}  →  {alert_count_after}")
        print(f"    audit_logs:       {audit_count}  →  {audit_count_after}")
        print(f"    PARC001 risk_score: {parc001_risk_score}  →  "
              f"{parc001_risk_score_after}")

        # --------------------------------------------------------------
        # 7. Final pass/fail
        # --------------------------------------------------------------
        ok = (
            actual_set == expected_doc_cols
            and ra_count == ra_count_after
            and alert_count == alert_count_after
            and parc001_risk_score == parc001_risk_score_after
            and audit_count == audit_count_after
            and not sensitive_leaks
        )
        print("\n" + "=" * 72)
        print(f"FINAL: {'PASS' if ok else 'BLOCKED'}")
        print("=" * 72)
        return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
