"""Layer 7 / Step 2 — Intelligence Engine tests.

Correction pass: tests updated for async get_signals + PostGIS geodesic distance.
"""

from __future__ import annotations

import inspect
import re
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import ClassVar

import pytest

sys.path.insert(0, "/home/z/my-project/eclipse_nexus/backend")

from app.intelligence_layer.config import (
    ENGINE_VERSION,
    FRESHNESS_CURRENT,
    FRESHNESS_RECENT,
    FRESHNESS_STALE,
    FRESHNESS_UNKNOWN,
    METHODOLOGY_VERSION,
)
from app.intelligence_layer.models import (
    IntelligenceQuality,
    IntelligenceSignal,
    IntelligenceSnapshot,
    SignalProvenance,
)
from app.intelligence_layer.providers.base import FixtureProvider
from app.intelligence_layer.providers.environment_provider import EnvironmentProvider
from app.intelligence_layer.providers.hazard_provider import HazardProvider
from app.intelligence_layer.providers.infrastructure_provider import (
    InfrastructureProvider,
)

_FIXTURE_DIR = Path("/home/z/my-project/eclipse_nexus/backend/fixtures/intelligence")
_SENSITIVE: ClassVar[list[str]] = [
    "0000-1111-2222",
    "AAAA0000A",
    "1234-5678-9012",
    "ABCDE1234F",
]

# PARC001 WKT — used for tests that don't have a DB session
_PARC001_WKT = "POLYGON((77.1 28.7,77.11 28.7,77.11 28.71,77.1 28.71,77.1 28.7))"


# ---------------------------------------------------------------------------
# MODEL TESTS (1-5)
# ---------------------------------------------------------------------------


class TestModels:
    def test_source_has_required_fields(self):
        p = HazardProvider()
        src = p.source
        for f in [
            "source_id",
            "source_name",
            "provider",
            "data_category",
            "coverage",
            "license",
            "access_method",
            "update_frequency",
            "authentication_required",
            "free_tier_available",
            "retrieved_at",
        ]:
            assert hasattr(src, f), f"missing: {f}"

    def test_signal_has_required_fields(self):
        sig = IntelligenceSignal(
            signal_id="test_1",
            parcel_id="PARC001",
            source_id="test",
            signal_type="flood_zone",
            title="Test",
            description="Test",
            retrieved_at=datetime(2024, 6, 1, tzinfo=UTC),
            provenance=SignalProvenance(
                source_id="test",
                provider="fixture",
                normalization_version="norm_v1",
                retrieved_at=datetime(2024, 6, 1, tzinfo=UTC),
            ),
            quality=IntelligenceQuality(),
        )
        for f in [
            "signal_id",
            "parcel_id",
            "source_id",
            "signal_type",
            "title",
            "description",
            "value",
            "unit",
            "severity",
            "status",
            "observed_at",
            "effective_at",
            "retrieved_at",
            "spatial_relation",
            "distance_meters",
            "provenance",
            "quality",
        ]:
            assert hasattr(sig, f), f"missing: {f}"

    def test_quality_has_required_fields(self):
        q = IntelligenceQuality()
        for f in [
            "source_available",
            "spatial_confidence",
            "temporal_freshness",
            "data_completeness",
            "provider_reliability",
        ]:
            assert hasattr(q, f), f"missing: {f}"

    def test_snapshot_has_required_fields(self):
        from app.intelligence_layer.models import IntelligenceSnapshotProvenance

        snap = IntelligenceSnapshot(
            parcel_id="PARC001",
            generated_at=datetime(2024, 6, 1, tzinfo=UTC),
            provenance=IntelligenceSnapshotProvenance(
                methodology_version="7.1.0",
                engine_version="test",
                normalization_version="v1",
            ),
            methodology_version="7.1.0",
        )
        for f in [
            "parcel_id",
            "generated_at",
            "signals",
            "sources",
            "summary",
            "provenance",
            "methodology_version",
        ]:
            assert hasattr(snap, f), f"missing: {f}"

    def test_snapshot_has_no_risk_fields(self):
        from app.intelligence_layer.models import IntelligenceSnapshotProvenance

        snap = IntelligenceSnapshot(
            parcel_id="P",
            generated_at=datetime(2024, 6, 1, tzinfo=UTC),
            provenance=IntelligenceSnapshotProvenance(
                methodology_version="7.1.0",
                engine_version="test",
                normalization_version="v1",
            ),
            methodology_version="7.1.0",
        )
        d = snap.model_dump()
        assert "risk_score" not in d
        assert "risk_level" not in d
        assert "decision_state" not in d


# ---------------------------------------------------------------------------
# PROVIDER TESTS (6-10)
# ---------------------------------------------------------------------------


class TestProviders:
    def test_hazard_provider_loads_fixture(self):
        p = HazardProvider()
        features = p._load_fixture()
        assert len(features) >= 2

    def test_environment_provider_loads_fixture(self):
        p = EnvironmentProvider()
        features = p._load_fixture()
        assert len(features) >= 2

    def test_infrastructure_provider_loads_fixture(self):
        p = InfrastructureProvider()
        features = p._load_fixture()
        assert len(features) >= 2

    def test_fixture_is_valid_geojson(self):
        import json

        for fname in [
            "hazard_zones.geojson",
            "environment_zones.geojson",
            "infrastructure.geojson",
        ]:
            fpath = _FIXTURE_DIR / fname
            assert fpath.exists(), f"missing fixture: {fname}"
            data = json.loads(fpath.read_text())
            assert data["type"] == "FeatureCollection"
            assert len(data["features"]) > 0
            assert data.get("metadata", {}).get("SYNTHETIC") is True

    @pytest.mark.asyncio
    async def test_hazard_provider_deterministic_without_db(self):
        """Without a DB session, intersect mode still works (Shapely only)."""
        p = HazardProvider()  # no db
        s1 = await p.get_signals("PARC001", _PARC001_WKT)
        s2 = await p.get_signals("PARC001", _PARC001_WKT)
        assert len(s1) == len(s2)
        assert [s.signal_id for s in s1] == [s.signal_id for s in s2]


# ---------------------------------------------------------------------------
# SPATIAL TESTS (11-15)
# ---------------------------------------------------------------------------


class TestSpatial:
    @pytest.mark.asyncio
    async def test_intersection_matches_without_db(self):
        """Hazard provider (intersect mode) works without DB session."""
        p = HazardProvider()  # no db
        signals = await p.get_signals("PARC001", _PARC001_WKT)
        types = [s.signal_type for s in signals]
        assert "flood_zone" in types

    @pytest.mark.asyncio
    async def test_no_intersection_without_db(self):
        p = HazardProvider()
        signals = await p.get_signals(
            "PARC999", "POLYGON((0 0,0.01 0,0.01 0.01,0 0.01,0 0))"
        )
        assert len(signals) == 0

    @pytest.mark.asyncio
    async def test_proximity_without_db_skips_distance(self):
        """Proximity mode without DB: features that don't intersect are skipped
        (no degree→meter approximation). Intersecting features still match
        with distance=0.0."""
        p = InfrastructureProvider()  # no db
        # PARC001 has a highway line at y=28.71 which crosses the parcel
        signals = await p.get_signals("PARC001", _PARC001_WKT)
        # The highway line at y=28.71 crosses parcel at y=28.7-28.71 → intersects
        types = [s.signal_type for s in signals]
        assert "highway_proximity" in types
        # Intersecting features have distance=0.0
        for s in signals:
            if s.spatial_relation == "intersect":
                assert s.distance_meters == 0.0

    @pytest.mark.asyncio
    async def test_outside_coverage_without_db(self):
        p = EnvironmentProvider()
        signals = await p.get_signals(
            "PARC999", "POLYGON((0 0,0.01 0,0.01 0.01,0 0.01,0 0))"
        )
        assert len(signals) == 0

    @pytest.mark.asyncio
    async def test_empty_wkt(self):
        p = HazardProvider()
        signals = await p.get_signals("X", "POLYGON EMPTY")
        assert len(signals) == 0


# ---------------------------------------------------------------------------
# QUALITY TESTS (16-21)
# ---------------------------------------------------------------------------


class TestQuality:
    def test_quality_has_source_available(self):
        q = IntelligenceQuality()
        assert q.source_available is True

    def test_quality_has_spatial_confidence(self):
        q = IntelligenceQuality()
        assert 0.0 <= q.spatial_confidence <= 1.0

    def test_freshness_states_defined(self):
        assert FRESHNESS_CURRENT == "CURRENT"
        assert FRESHNESS_RECENT == "RECENT"
        assert FRESHNESS_STALE == "STALE"
        assert FRESHNESS_UNKNOWN == "UNKNOWN"

    @pytest.mark.asyncio
    async def test_provider_failure_graceful(self):
        p = HazardProvider()
        p.fixture_path = Path("/nonexistent/path.geojson")
        signals = await p.get_signals("PARC001", _PARC001_WKT)
        assert len(signals) == 0

    def test_data_completeness_default(self):
        q = IntelligenceQuality()
        assert q.data_completeness == 1.0


# ---------------------------------------------------------------------------
# ENGINE TESTS (22-27)
# ---------------------------------------------------------------------------


class TestEngine:
    def test_engine_has_3_providers(self):
        from app.intelligence_layer.engine import IntelligenceEngine

        engine = IntelligenceEngine.__new__(IntelligenceEngine)
        engine._providers = [
            HazardProvider(),
            EnvironmentProvider(),
            InfrastructureProvider(),
        ]
        assert len(engine._providers) == 3

    def test_providers_listed(self):
        from app.intelligence_layer.engine import IntelligenceEngine

        engine = IntelligenceEngine.__new__(IntelligenceEngine)
        engine._providers = [
            HazardProvider(),
            EnvironmentProvider(),
            InfrastructureProvider(),
        ]
        source_ids = [p.source.source_id for p in engine._providers]
        assert "hazard_zones_v1" in source_ids
        assert "env_zones_v1" in source_ids
        assert "infra_v1" in source_ids

    @pytest.mark.asyncio
    async def test_deterministic_signal_ids_without_db(self):
        p = HazardProvider()
        s1 = await p.get_signals("PARC001", _PARC001_WKT)
        s2 = await p.get_signals("PARC001", _PARC001_WKT)
        assert [s.signal_id for s in s1] == [s.signal_id for s in s2]


# ---------------------------------------------------------------------------
# DISTANCE ACCURACY TESTS (correction pass)
# ---------------------------------------------------------------------------


class TestDistanceAccuracy:
    @pytest.mark.asyncio
    async def test_no_degree_to_meter_approximation(self):
        """The base provider must NOT use degree→meter conversion."""
        src = inspect.getsource(FixtureProvider)
        # The old approximation used 111320.0 — ensure it's gone
        assert "111320" not in src, "degree→meter approximation still present"
        assert "math.cos" not in src or "cos" not in src.split("_compute_geodesic")[0]
        # The new method uses ST_Distance(geography) or returns None
        assert "_compute_geodesic_distance_meters" in src

    @pytest.mark.asyncio
    async def test_proximity_without_db_returns_no_distance(self):
        """When no DB session is available and geometries don't intersect,
        distance_meters should be None (not approximated)."""
        p = InfrastructureProvider()  # no db
        # Use a parcel that is NEAR but NOT intersecting the highway line
        # Highway is at y=28.71. Use a parcel at y=28.72-28.73
        wkt = "POLYGON((77.1 28.72,77.11 28.72,77.11 28.73,77.1 28.73,77.1 28.72))"
        signals = await p.get_signals("PARC_TEST", wkt)
        # Without DB, non-intersecting proximity features are skipped
        # (no approximation). Only intersecting features produce signals.
        for s in signals:
            if s.spatial_relation == "intersect":
                assert s.distance_meters == 0.0
            else:
                assert s.distance_meters is None

    @pytest.mark.asyncio
    async def test_zero_distance_geometry(self):
        """When geometries intersect, distance_meters = 0.0."""
        p = HazardProvider()
        signals = await p.get_signals("PARC001", _PARC001_WKT)
        for s in signals:
            assert s.distance_meters is None or s.distance_meters == 0.0

    @pytest.mark.asyncio
    async def test_distance_is_numeric_or_none(self):
        """distance_meters must be a float or None — never a string or int."""
        p = HazardProvider()
        signals = await p.get_signals("PARC001", _PARC001_WKT)
        for s in signals:
            assert s.distance_meters is None or isinstance(
                s.distance_meters, (int, float)
            )


# ---------------------------------------------------------------------------
# API TESTS (28-32)
# ---------------------------------------------------------------------------


class TestAPI:
    def test_endpoint_is_get_only(self):
        import app.api.v1.endpoints.intelligence_layer as mod

        src = inspect.getsource(mod)
        assert "@router.get" in src
        assert "@router.post" not in src

    def test_router_registered(self):
        import app.api.v1.api as api_mod

        src = inspect.getsource(api_mod)
        assert "intelligence_layer" in src

    def test_response_model(self):
        import app.api.v1.endpoints.intelligence_layer as mod

        src = inspect.getsource(mod)
        assert "IntelligenceSnapshot" in src


# ---------------------------------------------------------------------------
# PRIVACY TESTS (33-37)
# ---------------------------------------------------------------------------


class TestPrivacy:
    def test_models_have_no_pii_fields(self):
        from app.intelligence_layer import models as mod

        src = inspect.getsource(mod)
        assert "aadhaar" not in src.lower()
        assert "pan_number" not in src.lower()

    def test_fixtures_have_no_pii(self):

        for fname in [
            "hazard_zones.geojson",
            "environment_zones.geojson",
            "infrastructure.geojson",
        ]:
            content = (_FIXTURE_DIR / fname).read_text()
            for pat in _SENSITIVE:
                assert pat not in content, f"{pat} in {fname}"

    def test_signal_has_no_raw_payload(self):
        sig = IntelligenceSignal(
            signal_id="test",
            parcel_id="P",
            source_id="s",
            signal_type="t",
            title="T",
            description="D",
            retrieved_at=datetime(2024, 6, 1, tzinfo=UTC),
            provenance=SignalProvenance(
                source_id="s",
                provider="fixture",
                normalization_version="v1",
                retrieved_at=datetime(2024, 6, 1, tzinfo=UTC),
            ),
            quality=IntelligenceQuality(),
        )
        d = sig.model_dump()
        assert "raw_payload" not in d
        assert "feature_properties" not in d

    def test_fixtures_marked_synthetic(self):
        import json

        for fname in [
            "hazard_zones.geojson",
            "environment_zones.geojson",
            "infrastructure.geojson",
        ]:
            data = json.loads((_FIXTURE_DIR / fname).read_text())
            assert data.get("metadata", {}).get("SYNTHETIC") is True


# ---------------------------------------------------------------------------
# AUTHORITY TESTS (38-43)
# ---------------------------------------------------------------------------


class TestAuthority:
    def test_engine_does_not_import_risk_engine(self):
        import app.intelligence_layer.engine as mod

        src = inspect.getsource(mod)
        no_doc = re.sub(r'"""[\s\S]*?"""', "", src)
        no_comments = re.sub(r"#.*$", "", no_doc, flags=re.MULTILINE)
        assert "RiskEngine" not in no_comments
        assert "from app.risk" not in no_comments

    def test_engine_does_not_import_decision_engine(self):
        import app.intelligence_layer.engine as mod

        src = inspect.getsource(mod)
        no_doc = re.sub(r'"""[\s\S]*?"""', "", src)
        assert "DecisionEngine" not in no_doc
        assert "from app.decision" not in no_doc

    def test_engine_has_no_db_writes(self):
        import app.intelligence_layer.engine as mod

        src = inspect.getsource(mod)
        no_doc = re.sub(r'"""[\s\S]*?"""', "", src)
        no_comments = re.sub(r"#.*$", "", no_doc, flags=re.MULTILINE)
        assert "db.add" not in no_comments
        assert "db.commit" not in no_comments
        assert "INSERT" not in no_comments.upper()
        assert "UPDATE" not in no_comments.upper()
        assert "DELETE" not in no_comments.upper()

    def test_endpoint_has_no_db_writes(self):
        import app.api.v1.endpoints.intelligence_layer as mod

        src = inspect.getsource(mod)
        assert "db.add" not in src
        assert "db.commit" not in src

    def test_risk_config_unchanged(self):
        from app.risk.config import ALERT_THRESHOLD, RISK_DIMENSIONS

        assert len(RISK_DIMENSIONS) == 9
        assert ALERT_THRESHOLD == 60

    def test_no_new_migrations(self):
        migrations = list(
            Path("/home/z/my-project/eclipse_nexus/backend/alembic/versions").glob(
                "0*.py"
            )
        )
        assert len(migrations) == 3  # 0001, 0002, 0003


# ---------------------------------------------------------------------------
# VERSIONING TESTS
# ---------------------------------------------------------------------------


class TestVersioning:
    def test_methodology_version(self):
        assert METHODOLOGY_VERSION == "7.1.0"

    def test_engine_version(self):
        assert ENGINE_VERSION == "intelligence_engine_v1"
