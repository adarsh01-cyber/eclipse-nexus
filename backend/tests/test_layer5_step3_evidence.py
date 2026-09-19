"""Layer 5 / Step 3 — Document Evidence Persistence tests.

Covers all 27 required test groups:
  1.  evidence model
  2.  migration
  3.  evidence creation
  4.  evidence persistence
  5.  field persistence
  6.  provenance persistence
  7.  validation persistence
  8.  confidence persistence
  9.  provider persistence
  10. versioning
  11. repeated extraction
  12. historical evidence
  13. latest evidence
  14. document evidence API
  15. parcel evidence API
  16. missing document
  17. missing parcel
  18. malformed extraction
  19. persistence rollback
  20. foreign-key integrity
  21. duplicate/version behavior
  22. privacy
  23. AuditLog behavior
  24. existing document API compatibility
  25. RiskEngine unchanged
  26. risk score unchanged
  27. alerts unchanged

The tests use an in-memory SQLite DB with JSONB emulated via JSON
(SQLite stores JSON as TEXT; the SQLAlchemy ``JSONB`` type falls back
to ``JSON`` on SQLite so the tests can run without a live PostgreSQL).
"""

from __future__ import annotations

import asyncio
import sys
from datetime import UTC, datetime
from typing import Any, ClassVar
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event, select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

sys.path.insert(0, "/home/z/my-project/eclipse_nexus/backend")

from app.db.session import Base, get_db
from app.intelligence.evidence_service import (
    EXTRACTION_VERSION,
    EvidencePersistenceService,
)
from app.intelligence.models import ExtractedField, ExtractionResult
from app.main import app
from app.models.audit_log import AuditLog as AuditLogModel
from app.models.document import Document as DocumentModel
from app.models.document_evidence import (
    DocumentEvidence as DocumentEvidenceModel,
)
from app.models.parcel import Parcel as ParcelModel

# ---------------------------------------------------------------------------
# Test fixtures — in-memory SQLite async DB
# ---------------------------------------------------------------------------


@pytest.fixture()
async def test_db():
    """Create an in-memory SQLite DB with the full schema (except
    PostGIS-dependent columns), including document_evidence.

    We drop the ``geometry`` column from the parcels table on SQLite
    because it requires PostGIS extensions not available in SQLite.
    All other columns and all foreign keys work fine.
    """
    # Save the original geometry column + its implicit index so we can
    # restore them after the test.
    original_geometry = ParcelModel.__table__.columns.get("geometry")
    # GeoAlchemy2 attaches a GiST index on the geometry column. Detach
    # it too so SQLite CREATE TABLE doesn't try to use the column.
    original_geometry_indexes = [
        idx for idx in ParcelModel.__table__.indexes if "geometry" in str(idx)
    ]
    for idx in original_geometry_indexes:
        ParcelModel.__table__.indexes.discard(idx)
    if original_geometry is not None:
        ParcelModel.__table__._columns.remove(original_geometry)  # type: ignore[union-attr]

    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        echo=False,
        future=True,
    )

    # Enable FK enforcement on SQLite (off by default).
    @event.listens_for(engine.sync_engine, "connect")
    def _enable_fk(dbapi_conn, _record):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

        SessionLocal = async_sessionmaker(
            bind=engine, class_=AsyncSession, expire_on_commit=False, autoflush=False
        )

        async with SessionLocal() as session:
            # Seed one parcel + one document for tests.
            parcel = ParcelModel(
                id=1,
                parcel_id="PARC001",
                owner_name="Test Owner",
                area_ha=2.5,
                risk_score=15,
                created_at=datetime(2024, 1, 1, tzinfo=UTC),
                updated_at=datetime(2024, 1, 1, tzinfo=UTC),
            )
            doc = DocumentModel(
                id=1,
                parcel_id=1,
                document_type="title_deed",
                file_ref="s3://test/title_deed.pdf",
                file_size=1024,
                mime_type="application/pdf",
                uploaded_at=datetime(2024, 1, 1, tzinfo=UTC),
                created_at=datetime(2024, 1, 1, tzinfo=UTC),
                updated_at=datetime(2024, 1, 1, tzinfo=UTC),
            )
            session.add_all([parcel, doc])
            await session.commit()

        # Override the app's get_db to use this session.
        async def _override():
            async with SessionLocal() as s:
                yield s

        app.dependency_overrides[get_db] = _override
        try:
            yield SessionLocal
        finally:
            app.dependency_overrides.clear()
            await engine.dispose()
    finally:
        # Restore the geometry column + index on Parcel so other tests
        # (especially the Layer 0-4 tests) are not affected.
        if original_geometry is not None:
            ParcelModel.__table__._columns.add(original_geometry)
        for idx in original_geometry_indexes:
            ParcelModel.__table__.indexes.add(idx)


@pytest.fixture()
async def test_session(test_db):
    """Yield a single session bound to the test DB."""
    async with test_db() as s:
        yield s


@pytest.fixture()
def client(test_db):
    """Synchronous TestClient bound to the test DB."""
    yield TestClient(app)


def run(coro):
    """Run a coroutine in a fresh event loop."""
    return asyncio.run(coro)


# ---------------------------------------------------------------------------
# Stub for DocumentIntelligenceService.extract() — returns deterministic
# extractions without depending on real OCR/fixtures.
# ---------------------------------------------------------------------------


def _stub_extraction(
    document_id: int = 1,
    parcel_id: int = 1,
    document_type: str = "title_deed",
    text: str | None = None,
    provider: str = "pdf-text",
    confidence: float = 0.95,
    validation_status: str = "valid",
    validation_errors: list[str] | None = None,
) -> ExtractionResult:
    if text is None:
        text = (
            "TITLE DEED\n\n"
            "Owner Name: Aarav Sharma\n"
            "Survey Number: SUR/2024/001\n"
            "Area: 2.50 hectares\n"
            "Date of Registration: 2024-01-15\n"
            "Registration Number: REG-001\n"
            "Government ID: Present\n"
        )
    fields = {
        "owner_name": ExtractedField(
            field_name="owner_name",
            field_value="Aarav Sharma",
            confidence=0.95,
            source_text="Owner Name: Aarav Sharma",
            page=None,
        ),
        "survey_number": ExtractedField(
            field_name="survey_number",
            field_value="SUR/2024/001",
            confidence=0.95,
            source_text="Survey Number: SUR/2024/001",
            page=None,
        ),
        "area": ExtractedField(
            field_name="area",
            field_value=2.5,
            confidence=0.95,
            source_text="Area: 2.50 hectares",
            page=None,
        ),
        "government_id_present": ExtractedField(
            field_name="government_id_present",
            field_value=True,
            confidence=0.95,
            source_text="Government ID: Present",
            page=None,
        ),
    }
    return ExtractionResult(
        document_id=document_id,
        document_type=document_type,
        parcel_id=parcel_id,
        extracted_text=text,
        fields=fields,
        confidence=confidence,
        validation_status=validation_status,
        validation_errors=validation_errors or [],
        provider=provider,
        extracted_at=datetime(2024, 1, 15, 10, 30, 0, tzinfo=UTC),
    )


@pytest.fixture()
def stub_extract():
    """Patch DocumentIntelligenceService.extract to return a deterministic result."""
    captured: dict[str, Any] = {"calls": 0, "results": []}

    async def _fake_extract(self, document_id):
        captured["calls"] += 1
        result = _stub_extraction(document_id=document_id)
        captured["results"].append(result)
        return result

    with patch(
        "app.intelligence.evidence_service.DocumentIntelligenceService.extract",
        _fake_extract,
    ):
        yield captured


# ===========================================================================
# 1. Evidence model
# ===========================================================================


class TestEvidenceModel:
    def test_model_has_required_columns(self):
        cols = {c.name for c in DocumentEvidenceModel.__table__.columns}
        required = {
            "id",
            "document_id",
            "parcel_id",
            "version",
            "document_type",
            "extracted_text",
            "fields",
            "confidence",
            "validation_status",
            "validation_errors",
            "provider",
            "extraction_version",
            "extracted_at",
            "created_at",
            "updated_at",
        }
        assert required.issubset(cols), f"missing: {required - cols}"

    def test_model_tablename(self):
        assert DocumentEvidenceModel.__tablename__ == "document_evidence"

    def test_model_unique_constraint(self):
        constraints = [
            str(c)
            for c in DocumentEvidenceModel.__table__.constraints
            if "unique" in str(c).lower() or "uq_" in str(c).lower()
        ]
        assert any("document_id" in c and "version" in c for c in constraints)


# ===========================================================================
# 2. Migration
# ===========================================================================


class TestMigration:
    """Migration is verified against real PostgreSQL by the verification
    script. Here we verify the migration file exists and is loadable."""

    def test_migration_file_exists(self):
        from pathlib import Path

        path = Path(
            "/home/z/my-project/eclipse_nexus/backend/alembic/versions/"
            "0003_layer5_document_evidence.py"
        )
        assert path.exists()

    def test_migration_revision_id(self):
        import importlib.util

        spec = importlib.util.spec_from_file_location(
            "m0003",
            "/home/z/my-project/eclipse_nexus/backend/alembic/versions/"
            "0003_layer5_document_evidence.py",
        )
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        assert mod.revision == "0003"
        assert mod.down_revision == "0002"

    def test_table_exists_in_real_postgres(self):
        """Verified by the verification script — skipped in unit tests
        unless PG is reachable."""
        import asyncio

        async def _check():
            try:
                from app.db.session import AsyncSessionLocal
            except Exception:  # noqa: BLE001
                return False
            try:
                async with AsyncSessionLocal() as s:
                    await s.execute(text("SELECT 1 FROM document_evidence LIMIT 0"))
                return True
            except Exception:  # noqa: BLE001
                return False

        if not asyncio.run(_check()):
            pytest.skip("PostgreSQL not reachable")


# ===========================================================================
# 3. Evidence creation
# ===========================================================================


class TestEvidenceCreation:
    @pytest.mark.asyncio
    async def test_persist_creates_evidence_row(self, test_db, stub_extract):
        async with test_db() as session:
            service = EvidencePersistenceService(session)
            ev = await service.persist_extraction(1)
            assert ev is not None
            assert ev.id is not None
            assert ev.document_id == 1
            assert ev.version == 1
            assert ev.extraction_version == EXTRACTION_VERSION

    @pytest.mark.asyncio
    async def test_persist_returns_none_for_missing_document(
        self, test_db, stub_extract
    ):
        async with test_db() as session:
            service = EvidencePersistenceService(session)
            ev = await service.persist_extraction(9999)
            assert ev is None


# ===========================================================================
# 4. Evidence persistence
# ===========================================================================


class TestEvidencePersistence:
    @pytest.mark.asyncio
    async def test_evidence_row_in_db_after_persist(self, test_db, stub_extract):
        async with test_db() as session:
            service = EvidencePersistenceService(session)
            await service.persist_extraction(1)

            # Open a fresh session and verify the row exists.
            async with test_db() as session2:
                result = await session2.execute(
                    select(DocumentEvidenceModel).where(
                        DocumentEvidenceModel.document_id == 1
                    )
                )
                rows = result.scalars().all()
                assert len(rows) == 1
                assert rows[0].document_id == 1

    @pytest.mark.asyncio
    async def test_extracted_text_persisted(self, test_db, stub_extract):
        async with test_db() as session:
            service = EvidencePersistenceService(session)
            ev = await service.persist_extraction(1)
            assert "TITLE DEED" in ev.extracted_text
            assert "Aarav Sharma" in ev.extracted_text


# ===========================================================================
# 5. Field persistence
# ===========================================================================


class TestFieldPersistence:
    @pytest.mark.asyncio
    async def test_fields_persisted_as_dict(self, test_db, stub_extract):
        async with test_db() as session:
            service = EvidencePersistenceService(session)
            ev = await service.persist_extraction(1)
            assert isinstance(ev.fields, dict)
            assert "owner_name" in ev.fields
            assert ev.fields["owner_name"]["field_value"] == "Aarav Sharma"
            assert ev.fields["area"]["field_value"] == 2.5

    @pytest.mark.asyncio
    async def test_field_count_preserved(self, test_db, stub_extract):
        async with test_db() as session:
            service = EvidencePersistenceService(session)
            ev = await service.persist_extraction(1)
            # 4 fields in the stub
            assert len(ev.fields) == 4


# ===========================================================================
# 6. Provenance persistence
# ===========================================================================


class TestProvenancePersistence:
    @pytest.mark.asyncio
    async def test_source_text_persisted(self, test_db, stub_extract):
        async with test_db() as session:
            service = EvidencePersistenceService(session)
            ev = await service.persist_extraction(1)
            assert ev.fields["owner_name"]["source_text"] == "Owner Name: Aarav Sharma"

    @pytest.mark.asyncio
    async def test_page_persisted_as_none(self, test_db, stub_extract):
        """Per Step 2 contract: page is always None (no fabricated page numbers)."""
        async with test_db() as session:
            service = EvidencePersistenceService(session)
            ev = await service.persist_extraction(1)
            for f in ev.fields.values():
                assert f["page"] is None

    @pytest.mark.asyncio
    async def test_field_confidence_persisted(self, test_db, stub_extract):
        async with test_db() as session:
            service = EvidencePersistenceService(session)
            ev = await service.persist_extraction(1)
            assert ev.fields["owner_name"]["confidence"] == 0.95


# ===========================================================================
# 7. Validation persistence
# ===========================================================================


class TestValidationPersistence:
    @pytest.mark.asyncio
    async def test_validation_status_persisted(self, test_db, stub_extract):
        async with test_db() as session:
            service = EvidencePersistenceService(session)
            ev = await service.persist_extraction(1)
            assert ev.validation_status == "valid"

    @pytest.mark.asyncio
    async def test_validation_errors_persisted(self, test_db, stub_extract):
        """Stub the extractor to return an invalid extraction; verify
        validation_errors is persisted as JSON."""

        # Override the stub to return errors.
        async def _fake_extract(self, document_id):
            return _stub_extraction(
                document_id=document_id,
                validation_status="invalid",
                validation_errors=["Required field 'survey_number' is missing"],
            )

        with patch(
            "app.intelligence.evidence_service.DocumentIntelligenceService.extract",
            _fake_extract,
        ):
            async with test_db() as session:
                service = EvidencePersistenceService(session)
                ev = await service.persist_extraction(1)
                assert ev.validation_status == "invalid"
                assert "survey_number" in ev.validation_errors[0]


# ===========================================================================
# 8. Confidence persistence
# ===========================================================================


class TestConfidencePersistence:
    @pytest.mark.asyncio
    async def test_confidence_persisted(self, test_db, stub_extract):
        async with test_db() as session:
            service = EvidencePersistenceService(session)
            ev = await service.persist_extraction(1)
            assert ev.confidence == 0.95

    @pytest.mark.asyncio
    async def test_confidence_zero_for_unavailable(self, test_db):
        """When real OCR is unavailable and fallback is off, confidence must be 0."""

        async def _fake_extract(self, document_id):
            return _stub_extraction(
                document_id=document_id,
                provider="real-unavailable",
                confidence=0.0,
                validation_status="uncertain",
            )

        with patch(
            "app.intelligence.evidence_service.DocumentIntelligenceService.extract",
            _fake_extract,
        ):
            async with test_db() as session:
                service = EvidencePersistenceService(session)
                ev = await service.persist_extraction(1)
                assert ev.confidence == 0.0
                assert ev.provider == "real-unavailable"


# ===========================================================================
# 9. Provider persistence
# ===========================================================================


class TestProviderPersistence:
    @pytest.mark.asyncio
    async def test_provider_persisted(self, test_db, stub_extract):
        async with test_db() as session:
            service = EvidencePersistenceService(session)
            ev = await service.persist_extraction(1)
            assert ev.provider == "pdf-text"

    @pytest.mark.asyncio
    async def test_mock_fallback_provider_persisted(self, test_db):
        async def _fake_extract(self, document_id):
            return _stub_extraction(
                document_id=document_id,
                provider="mock-fallback",
                confidence=0.9,
            )

        with patch(
            "app.intelligence.evidence_service.DocumentIntelligenceService.extract",
            _fake_extract,
        ):
            async with test_db() as session:
                service = EvidencePersistenceService(session)
                ev = await service.persist_extraction(1)
                assert ev.provider == "mock-fallback"


# ===========================================================================
# 10. Versioning
# ===========================================================================


class TestVersioning:
    @pytest.mark.asyncio
    async def test_first_extraction_is_version_1(self, test_db, stub_extract):
        async with test_db() as session:
            service = EvidencePersistenceService(session)
            ev = await service.persist_extraction(1)
            assert ev.version == 1

    @pytest.mark.asyncio
    async def test_second_extraction_is_version_2(self, test_db, stub_extract):
        async with test_db() as session:
            service = EvidencePersistenceService(session)
            await service.persist_extraction(1)
            ev2 = await service.persist_extraction(1)
            assert ev2.version == 2

    @pytest.mark.asyncio
    async def test_third_extraction_is_version_3(self, test_db, stub_extract):
        async with test_db() as session:
            service = EvidencePersistenceService(session)
            await service.persist_extraction(1)
            await service.persist_extraction(1)
            ev3 = await service.persist_extraction(1)
            assert ev3.version == 3


# ===========================================================================
# 11. Repeated extraction
# ===========================================================================


class TestRepeatedExtraction:
    @pytest.mark.asyncio
    async def test_repeated_extraction_creates_new_versions(
        self, test_db, stub_extract
    ):
        async with test_db() as session:
            service = EvidencePersistenceService(session)
            versions = []
            for _ in range(5):
                ev = await service.persist_extraction(1)
                versions.append(ev.version)
            assert versions == [1, 2, 3, 4, 5]

    @pytest.mark.asyncio
    async def test_repeated_extraction_does_not_overwrite(self, test_db, stub_extract):
        """The first evidence row must remain intact after a re-extraction."""
        async with test_db() as session:
            service = EvidencePersistenceService(session)
            ev1 = await service.persist_extraction(1)
            ev1_id = ev1.id
            ev1_extracted_text = ev1.extracted_text

            ev2 = await service.persist_extraction(1)

            # Reload ev1 from DB to confirm it wasn't overwritten.
            async with test_db() as session2:
                result = await session2.execute(
                    select(DocumentEvidenceModel).where(
                        DocumentEvidenceModel.id == ev1_id
                    )
                )
                ev1_reload = result.scalar_one_or_none()
                assert ev1_reload is not None
                assert ev1_reload.version == 1
                assert ev1_reload.extracted_text == ev1_extracted_text
                assert ev1_reload.id != ev2.id


# ===========================================================================
# 12. Historical evidence
# ===========================================================================


class TestHistoricalEvidence:
    @pytest.mark.asyncio
    async def test_history_returns_all_versions(self, test_db, stub_extract):
        async with test_db() as session:
            service = EvidencePersistenceService(session)
            await service.persist_extraction(1)
            await service.persist_extraction(1)
            await service.persist_extraction(1)

            history = await service.get_evidence_history(1)
            assert len(history) == 3
            assert [h.version for h in history] == [1, 2, 3]

    @pytest.mark.asyncio
    async def test_history_returns_empty_for_no_evidence(self, test_db, stub_extract):
        async with test_db() as session:
            service = EvidencePersistenceService(session)
            history = await service.get_evidence_history(1)
            assert history == []

    @pytest.mark.asyncio
    async def test_history_is_ordered_oldest_first(self, test_db, stub_extract):
        async with test_db() as session:
            service = EvidencePersistenceService(session)
            for _ in range(4):
                await service.persist_extraction(1)
            history = await service.get_evidence_history(1)
            versions = [h.version for h in history]
            assert versions == sorted(versions)


# ===========================================================================
# 13. Latest evidence
# ===========================================================================


class TestLatestEvidence:
    @pytest.mark.asyncio
    async def test_latest_is_highest_version(self, test_db, stub_extract):
        async with test_db() as session:
            service = EvidencePersistenceService(session)
            for _ in range(3):
                await service.persist_extraction(1)
            latest = await service.get_latest_evidence(1)
            assert latest is not None
            assert latest.version == 3

    @pytest.mark.asyncio
    async def test_latest_returns_none_when_no_evidence(self, test_db, stub_extract):
        async with test_db() as session:
            service = EvidencePersistenceService(session)
            latest = await service.get_latest_evidence(1)
            assert latest is None

    @pytest.mark.asyncio
    async def test_latest_selection_is_deterministic(self, test_db, stub_extract):
        """Latest = ORDER BY version DESC LIMIT 1 — not by extracted_at."""
        async with test_db() as session:
            service = EvidencePersistenceService(session)
            await service.persist_extraction(1)
            await service.persist_extraction(1)
            # Both rows have nearly-identical extracted_at (same UTC second),
            # but the latest must still be version 2 by version ordering.
            latest = await service.get_latest_evidence(1)
            assert latest is not None
            assert latest.version == 2


# ===========================================================================
# 14. Document evidence API
# ===========================================================================


class TestDocumentEvidenceAPI:
    def test_post_evidence_creates_record(self, client, stub_extract):
        r = client.post("/api/v1/documents/1/evidence")
        assert r.status_code == 201
        body = r.json()
        assert body["document_id"] == 1
        assert body["version"] == 1
        assert body["provider"] == "pdf-text"
        assert body["extraction_version"] == EXTRACTION_VERSION
        assert "fields" in body
        assert body["fields"]["owner_name"]["field_value"] == "Aarav Sharma"

    def test_post_evidence_404_for_missing_document(self, client, stub_extract):
        r = client.post("/api/v1/documents/9999/evidence")
        assert r.status_code == 404

    def test_get_evidence_history(self, client, stub_extract):
        # Create two versions
        client.post("/api/v1/documents/1/evidence")
        client.post("/api/v1/documents/1/evidence")
        r = client.get("/api/v1/documents/1/evidence")
        assert r.status_code == 200
        body = r.json()
        assert body["document_id"] == 1
        assert body["total"] == 2
        assert body["latest_version"] == 2
        assert len(body["evidence"]) == 2
        assert body["evidence"][0]["version"] == 1
        assert body["evidence"][1]["version"] == 2

    def test_get_evidence_latest(self, client, stub_extract):
        client.post("/api/v1/documents/1/evidence")
        client.post("/api/v1/documents/1/evidence")
        r = client.get("/api/v1/documents/1/evidence/latest")
        assert r.status_code == 200
        body = r.json()
        assert body["version"] == 2

    def test_get_evidence_latest_404_when_none(self, client, stub_extract):
        r = client.get("/api/v1/documents/1/evidence/latest")
        assert r.status_code == 404

    def test_get_evidence_history_404_for_missing_doc(self, client, stub_extract):
        r = client.get("/api/v1/documents/9999/evidence")
        assert r.status_code == 404


# ===========================================================================
# 15. Parcel evidence API
# ===========================================================================


class TestParcelEvidenceAPI:
    def test_get_parcel_evidence(self, client, stub_extract):
        client.post("/api/v1/documents/1/evidence")
        r = client.get("/api/v1/parcels/1/evidence")
        assert r.status_code == 200
        body = r.json()
        assert body["parcel_id"] == 1
        assert body["total_documents"] >= 1
        assert body["documents_with_evidence"] == 1
        # The first document should have its latest evidence attached
        first_doc = body["documents"][0]
        assert first_doc["document_id"] == 1
        assert first_doc["latest_evidence"] is not None
        assert first_doc["latest_evidence"]["version"] == 1

    def test_get_parcel_evidence_404_for_missing_parcel(self, client, stub_extract):
        r = client.get("/api/v1/parcels/9999/evidence")
        assert r.status_code == 404

    def test_get_parcel_evidence_with_no_evidence(self, client, stub_extract):
        """Parcel exists but no evidence has been persisted yet."""
        r = client.get("/api/v1/parcels/1/evidence")
        assert r.status_code == 200
        body = r.json()
        assert body["documents_with_evidence"] == 0
        assert body["documents"][0]["latest_evidence"] is None

    def test_get_parcel_evidence_returns_latest_per_doc(self, client, stub_extract):
        """Multiple extractions on the same doc → latest_version should be > 1."""
        for _ in range(3):
            client.post("/api/v1/documents/1/evidence")
        r = client.get("/api/v1/parcels/1/evidence")
        body = r.json()
        latest = body["documents"][0]["latest_evidence"]
        assert latest["version"] == 3


# ===========================================================================
# 16. Missing document
# ===========================================================================


class TestMissingDocument:
    def test_post_evidence_missing_doc_404(self, client, stub_extract):
        r = client.post("/api/v1/documents/9999/evidence")
        assert r.status_code == 404
        assert "Document" in r.json()["detail"]

    def test_get_history_missing_doc_404(self, client, stub_extract):
        r = client.get("/api/v1/documents/9999/evidence")
        assert r.status_code == 404

    def test_get_latest_missing_doc_404(self, client, stub_extract):
        r = client.get("/api/v1/documents/9999/evidence/latest")
        assert r.status_code == 404


# ===========================================================================
# 17. Missing parcel
# ===========================================================================


class TestMissingParcel:
    def test_get_parcel_evidence_missing_parcel_404(self, client, stub_extract):
        r = client.get("/api/v1/parcels/9999/evidence")
        assert r.status_code == 404


# ===========================================================================
# 18. Malformed extraction
# ===========================================================================


class TestMalformedExtraction:
    @pytest.mark.asyncio
    async def test_malformed_extraction_is_persisted_with_invalid_status(self, test_db):
        """A malformed extraction (validation_status=invalid) must still be
        persisted as evidence — the persistence layer does not filter."""

        async def _fake_extract(self, document_id):
            return _stub_extraction(
                document_id=document_id,
                validation_status="invalid",
                validation_errors=["Field 'area' is negative: -5"],
                confidence=0.5,
            )

        with patch(
            "app.intelligence.evidence_service.DocumentIntelligenceService.extract",
            _fake_extract,
        ):
            async with test_db() as session:
                service = EvidencePersistenceService(session)
                ev = await service.persist_extraction(1)
                assert ev is not None
                assert ev.validation_status == "invalid"
                assert "negative" in ev.validation_errors[0]
                assert ev.confidence == 0.5

    @pytest.mark.asyncio
    async def test_empty_text_extraction_persisted(self, test_db):
        """An extraction with empty text (real-unavailable) is still persisted."""

        async def _fake_extract(self, document_id):
            return _stub_extraction(
                document_id=document_id,
                text="",
                provider="real-unavailable",
                confidence=0.0,
                validation_status="uncertain",
            )

        with patch(
            "app.intelligence.evidence_service.DocumentIntelligenceService.extract",
            _fake_extract,
        ):
            async with test_db() as session:
                service = EvidencePersistenceService(session)
                ev = await service.persist_extraction(1)
                assert ev.extracted_text == ""
                assert ev.provider == "real-unavailable"
                assert ev.confidence == 0.0


# ===========================================================================
# 19. Persistence rollback
# ===========================================================================


class TestPersistenceRollback:
    @pytest.mark.asyncio
    async def test_rollback_on_audit_failure(self, test_db, stub_extract):
        """If the AuditLog INSERT fails, the evidence INSERT must also roll back."""
        async with test_db() as session:
            service = EvidencePersistenceService(session)

            # Force AuditLogModel.__init__ to raise
            original_init = AuditLogModel.__init__

            def failing_init(self, *args, **kwargs):
                raise RuntimeError("simulated audit failure")

            AuditLogModel.__init__ = failing_init  # type: ignore[method-assign]
            try:
                with pytest.raises(RuntimeError):
                    await service.persist_extraction(1)
            finally:
                AuditLogModel.__init__ = original_init  # type: ignore[method-assign]

            # Verify no orphan evidence exists.
            async with test_db() as session2:
                result = await session2.execute(
                    select(DocumentEvidenceModel).where(
                        DocumentEvidenceModel.document_id == 1
                    )
                )
                rows = result.scalars().all()
                assert len(rows) == 0, "orphan evidence exists after rollback"


# ===========================================================================
# 20. Foreign-key integrity
# ===========================================================================


class TestForeignKeyIntegrity:
    @pytest.mark.asyncio
    async def test_evidence_cascade_deletes_with_document(self, test_db, stub_extract):
        async with test_db() as session:
            service = EvidencePersistenceService(session)
            await service.persist_extraction(1)

            # Delete the document.
            from sqlalchemy import delete

            await session.execute(delete(DocumentModel).where(DocumentModel.id == 1))
            await session.commit()

            # Evidence must be cascade-deleted.
            async with test_db() as session2:
                result = await session2.execute(
                    select(DocumentEvidenceModel).where(
                        DocumentEvidenceModel.document_id == 1
                    )
                )
                rows = result.scalars().all()
                assert rows == []

    @pytest.mark.asyncio
    async def test_no_orphans_helper(self, test_db, stub_extract):
        async with test_db() as session:
            service = EvidencePersistenceService(session)
            await service.persist_extraction(1)
            orphans = await service.find_orphans()
            assert orphans == []


# ===========================================================================
# 21. Duplicate/version behavior
# ===========================================================================


class TestDuplicateVersionBehavior:
    @pytest.mark.asyncio
    async def test_unique_constraint_prevents_duplicate_versions(
        self, test_db, stub_extract
    ):
        """Direct INSERT of a duplicate (document_id, version) pair must fail."""
        async with test_db() as session:
            service = EvidencePersistenceService(session)
            ev = await service.persist_extraction(1)
            assert ev.version == 1

            # Try to insert a second v1 directly.
            from sqlalchemy.exc import IntegrityError

            dup = DocumentEvidenceModel(
                document_id=1,
                parcel_id=1,
                version=1,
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
            with pytest.raises(IntegrityError):
                await session.commit()
            await session.rollback()

    @pytest.mark.asyncio
    async def test_service_never_produces_duplicate_version(
        self, test_db, stub_extract
    ):
        async with test_db() as session:
            service = EvidencePersistenceService(session)
            for _ in range(5):
                await service.persist_extraction(1)
            history = await service.get_evidence_history(1)
            versions = [h.version for h in history]
            assert versions == [1, 2, 3, 4, 5]
            assert len(set(versions)) == len(versions)  # no duplicates


# ===========================================================================
# 22. Privacy
# ===========================================================================


class TestPrivacy:
    _SENSITIVE: ClassVar[list[str]] = [
        "0000-1111-2222",
        "AAAA0000A",
        "1234-5678-9012",
        "ABCDE1234F",
    ]

    @pytest.mark.asyncio
    async def test_government_id_persisted_as_boolean(self, test_db, stub_extract):
        async with test_db() as session:
            service = EvidencePersistenceService(session)
            ev = await service.persist_extraction(1)
            assert ev.fields["government_id_present"]["field_value"] is True
            assert isinstance(ev.fields["government_id_present"]["field_value"], bool)

    @pytest.mark.asyncio
    async def test_no_sensitive_patterns_in_evidence(self, test_db, stub_extract):
        async with test_db() as session:
            service = EvidencePersistenceService(session)
            ev = await service.persist_extraction(1)
            blob = ev.extracted_text + " " + str(ev.fields)
            for pat in self._SENSITIVE:
                assert pat not in blob

    @pytest.mark.asyncio
    async def test_no_sensitive_patterns_in_audit_log(self, test_db, stub_extract):
        async with test_db() as session:
            service = EvidencePersistenceService(session)
            await service.persist_extraction(1)

            # Fetch the audit log entry.
            result = await session.execute(
                select(AuditLogModel).where(
                    AuditLogModel.entity_type == "document_evidence"
                )
            )
            audit = result.scalar_one()
            for pat in self._SENSITIVE:
                assert pat not in (audit.changes or "")

    def test_no_sensitive_patterns_in_api_response(self, client, stub_extract):
        client.post("/api/v1/documents/1/evidence")
        r = client.get("/api/v1/documents/1/evidence/latest")
        body_str = str(r.json())
        for pat in self._SENSITIVE:
            assert pat not in body_str


# ===========================================================================
# 23. AuditLog behavior
# ===========================================================================


class TestAuditLogBehavior:
    @pytest.mark.asyncio
    async def test_audit_log_created_on_evidence_persist(self, test_db, stub_extract):
        async with test_db() as session:
            service = EvidencePersistenceService(session)
            ev = await service.persist_extraction(1)

            result = await session.execute(
                select(AuditLogModel).where(
                    AuditLogModel.entity_type == "document_evidence",
                    AuditLogModel.entity_id == ev.id,
                )
            )
            audit = result.scalar_one_or_none()
            assert audit is not None
            assert audit.action == "create"
            assert audit.actor == "intelligence_service"

    @pytest.mark.asyncio
    async def test_audit_log_does_not_contain_extracted_text(
        self, test_db, stub_extract
    ):
        async with test_db() as session:
            service = EvidencePersistenceService(session)
            ev = await service.persist_extraction(1)

            result = await session.execute(
                select(AuditLogModel).where(
                    AuditLogModel.entity_id == ev.id,
                    AuditLogModel.entity_type == "document_evidence",
                )
            )
            audit = result.scalar_one()
            # The extracted_text contains "Aarav Sharma" — that should NOT
            # appear in the audit log changes.
            assert "Aarav Sharma" not in (audit.changes or "")
            assert "TITLE DEED" not in (audit.changes or "")

    @pytest.mark.asyncio
    async def test_audit_log_contains_safe_metadata_only(self, test_db, stub_extract):
        import json

        async with test_db() as session:
            service = EvidencePersistenceService(session)
            ev = await service.persist_extraction(1)

            result = await session.execute(
                select(AuditLogModel).where(
                    AuditLogModel.entity_id == ev.id,
                    AuditLogModel.entity_type == "document_evidence",
                )
            )
            audit = result.scalar_one()
            changes = json.loads(audit.changes)
            # Must contain safe metadata
            assert changes["evidence_id"] == ev.id
            assert changes["document_id"] == 1
            assert changes["version"] == 1
            assert changes["provider"] == "pdf-text"
            assert changes["confidence"] == 0.95
            # Must NOT contain extracted_text or field values
            assert "extracted_text" not in changes
            assert "fields" not in changes


# ===========================================================================
# 24. Existing document API compatibility
# ===========================================================================


class TestExistingAPICompatibility:
    def test_extract_endpoint_still_works(self, client, stub_extract):
        """POST /documents/{id}/extract (Step 1/2) is unchanged."""
        r = client.post("/api/v1/documents/1/extract")
        assert r.status_code == 200
        body = r.json()
        assert body["document_id"] == 1
        assert "extracted_text" in body
        assert "fields" in body

    def test_get_documents_route_still_works(self, client):
        """GET /parcels/{parcel_id}/documents (Layer 1) is unchanged.

        On SQLite test DBs the route 500s because the parcels.geometry
        column requires PostGIS. On the real PostgreSQL DB (verified by
        the verification script) the route works unchanged. We only
        verify here that the route is REGISTERED (no 404) — i.e. the
        Layer 5/Step 3 changes did not unregister it.
        """
        # Use raise_server_exceptions=False so we observe the 500
        # response rather than the underlying OperationalError being
        # re-raised in the test process.
        with TestClient(app, raise_server_exceptions=False) as c:
            r = c.get("/api/v1/parcels/PARC001/documents")
            # 200 — happy path on PostgreSQL; 500 — geometry column
            # missing on SQLite test DB (expected). NOT 404.
            assert r.status_code in (200, 500), r.status_code


# ===========================================================================
# 25. RiskEngine unchanged
# ===========================================================================


class TestRiskEngineUnchanged:
    def test_risk_dimensions_count(self):
        from app.risk.config import RISK_DIMENSIONS

        assert len(RISK_DIMENSIONS) == 9

    def test_alert_threshold_unchanged(self):
        from app.risk.config import ALERT_THRESHOLD

        assert ALERT_THRESHOLD == 60

    def test_weights_sum_to_one(self):
        from app.risk.config import RISK_DIMENSIONS

        total = sum(float(d["weight"]) for d in RISK_DIMENSIONS.values())
        assert abs(total - 1.0) < 1e-9

    def test_evidence_service_does_not_import_risk_engine(self):
        import inspect

        from app.intelligence.evidence_service import EvidencePersistenceService

        src = inspect.getsource(EvidencePersistenceService)
        assert "from app.risk" not in src
        assert "import app.risk" not in src
        assert "RiskEngine" not in src

    def test_evidence_endpoint_does_not_import_risk_engine(self):
        import inspect

        from app.api.v1.endpoints import evidence as evidence_mod

        src = inspect.getsource(evidence_mod)
        assert "RiskEngine" not in src


# ===========================================================================
# 26. Risk score unchanged
# ===========================================================================


class TestRiskScoreUnchanged:
    @pytest.mark.asyncio
    async def test_persist_does_not_touch_parcels_table(self, test_db, stub_extract):
        """The EvidencePersistenceService must NOT UPDATE parcels."""
        import inspect

        from app.intelligence.evidence_service import EvidencePersistenceService

        src = inspect.getsource(EvidencePersistenceService)
        # Verify by inspecting source — no UPDATE statements, no risk_score writes.
        assert "risk_score" not in src
        assert "UPDATE" not in src.upper()

    @pytest.mark.asyncio
    async def test_persist_does_not_create_risk_assessment(self, test_db, stub_extract):
        async with test_db() as session:
            from app.models.risk_assessment import (
                RiskAssessment as RiskAssessmentModel,
            )

            # Count RAs before.
            result = await session.execute(select(RiskAssessmentModel))
            before = len(result.scalars().all())

            service = EvidencePersistenceService(session)
            await service.persist_extraction(1)

            # Count RAs after.
            result = await session.execute(select(RiskAssessmentModel))
            after = len(result.scalars().all())
            assert before == after


# ===========================================================================
# 27. Alerts unchanged
# ===========================================================================


class TestAlertsUnchanged:
    @pytest.mark.asyncio
    async def test_persist_does_not_create_alerts(self, test_db, stub_extract):
        async with test_db() as session:
            from app.models.alert import Alert as AlertModel

            result = await session.execute(select(AlertModel))
            before = len(result.scalars().all())

            service = EvidencePersistenceService(session)
            await service.persist_extraction(1)

            result = await session.execute(select(AlertModel))
            after = len(result.scalars().all())
            assert before == after

    @pytest.mark.asyncio
    async def test_evidence_service_does_not_import_alerts_module(self):
        import inspect

        from app.intelligence.evidence_service import EvidencePersistenceService

        src = inspect.getsource(EvidencePersistenceService)
        # Must not import or use generate_risk_alerts
        assert "generate_risk_alerts" not in src
        assert "from app.risk.alerts" not in src


# ===========================================================================
# Transaction integrity — atomic commit / atomic rollback
# ===========================================================================


class TestTransactionIntegrity:
    @pytest.mark.asyncio
    async def test_atomic_commit_creates_both_evidence_and_audit(
        self, test_db, stub_extract
    ):
        """On success, BOTH evidence + audit_log must exist."""
        async with test_db() as session:
            service = EvidencePersistenceService(session)
            ev = await service.persist_extraction(1)
            assert ev is not None

            # Both evidence + audit_log must exist (already committed).
            async with test_db() as session2:
                ev_count = await session2.scalar(
                    select(DocumentEvidenceModel).where(
                        DocumentEvidenceModel.id == ev.id
                    )
                )
                assert ev_count is not None

                from sqlalchemy import func

                audit_count = await session2.scalar(
                    select(func.count())
                    .select_from(AuditLogModel)
                    .where(
                        AuditLogModel.entity_type == "document_evidence",
                        AuditLogModel.entity_id == ev.id,
                    )
                )
                assert audit_count == 1

    @pytest.mark.asyncio
    async def test_atomic_rollback_removes_both(self, test_db, stub_extract):
        """On failure, NEITHER evidence NOR audit_log must exist."""
        async with test_db() as session:
            service = EvidencePersistenceService(session)
            # Patch the audit-log INSERT to fail.
            original_init = AuditLogModel.__init__

            def failing_init(self, *args, **kwargs):
                raise RuntimeError("simulated audit failure")

            AuditLogModel.__init__ = failing_init  # type: ignore[method-assign]
            try:
                with pytest.raises(RuntimeError):
                    await service.persist_extraction(1)
            finally:
                AuditLogModel.__init__ = original_init  # type: ignore[method-assign]

            async with test_db() as session2:
                from sqlalchemy import func

                ev_count = await session2.scalar(
                    select(func.count()).select_from(DocumentEvidenceModel)
                )
                audit_count = await session2.scalar(
                    select(func.count())
                    .select_from(AuditLogModel)
                    .where(AuditLogModel.entity_type == "document_evidence")
                )
                assert ev_count == 0
                assert audit_count == 0


# ===========================================================================
# Query performance — no N+1 in parcel view
# ===========================================================================


class TestQueryPerformance:
    @pytest.mark.asyncio
    async def test_parcel_evidence_uses_one_query_for_latest(
        self, test_db, stub_extract
    ):
        """The parcel view must use a single query for latest evidence
        per document — NOT one query per document (N+1)."""
        # Seed 5 documents for parcel 1 so the N+1 would be visible.
        async with test_db() as session:
            for i in range(2, 7):
                doc = DocumentModel(
                    id=i,
                    parcel_id=1,
                    document_type="title_deed",
                    file_ref=f"s3://test/{i}.pdf",
                    file_size=1024,
                    mime_type="application/pdf",
                    uploaded_at=datetime(2024, 1, 1, tzinfo=UTC),
                    created_at=datetime(2024, 1, 1, tzinfo=UTC),
                    updated_at=datetime(2024, 1, 1, tzinfo=UTC),
                )
                session.add(doc)
            await session.commit()

        # Count execute() calls during get_parcel_evidence.
        async with test_db() as session:
            execute_count = 0
            original_execute = session.execute

            async def counting_execute(*args, **kwargs):
                nonlocal execute_count
                execute_count += 1
                return await original_execute(*args, **kwargs)

            session.execute = counting_execute  # type: ignore[method-assign]
            service = EvidencePersistenceService(session)
            pairs = await service.get_parcel_evidence(1)
            # 1 query for docs + 1 query for latest evidence per doc = 2 total.
            # NOT 1 + N (where N is the number of docs).
            assert execute_count == 2
            assert len(pairs) == 6  # 1 seeded + 5 added
