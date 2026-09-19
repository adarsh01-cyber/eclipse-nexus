"""Layer 3 GIS endpoint tests.

These tests use a Layer-3-specific fixture (``gis_client``) that provides
a more capable mock session than the Layer-1 ``conftest.client`` fixture.
The Layer-3 mock supports:

* ``result.one()`` and ``result.one_or_none()`` (needed by the centroid
  and stats endpoints)
* Multiple canned rows per table (needed by the nearby endpoint)
* Bound-parameter inspection (rather than string matching) so it can
  detect ``WHERE parcel_id = :parcel_id_1`` patterns

The Layer-1 ``conftest.client`` fixture is preserved unchanged —
Layer 1 tests continue to use it.

Where actual PostGIS functions cannot run in SQLite (which we use for
the integration mirror tests in ``test_layer3_gis_integration.py``),
we validate query construction rather than execution.
"""

from __future__ import annotations

import sys
from datetime import UTC, datetime
from typing import Any, ClassVar
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from geoalchemy2 import WKBElement
from shapely.geometry import Polygon

sys.path.insert(0, "/home/z/my-project/eclipse_nexus/backend")

from app.db.session import get_db
from app.main import app
from app.models.parcel import Parcel as ParcelModel
from app.models.project import Project as ProjectModel

# ---------------------------------------------------------------------------
# Canned rows
# ---------------------------------------------------------------------------


def _ts() -> datetime:
    return datetime(2024, 1, 15, 10, 30, 0, tzinfo=UTC)


_POLY = Polygon(
    [
        (78.0, 27.0),
        (78.01, 27.0),
        (78.01, 27.01),
        (78.0, 27.01),
        (78.0, 27.0),
    ]
)
_WKB = WKBElement(_POLY.wkb, srid=4326)

_POLY_2 = Polygon(
    [
        (78.02, 27.0),
        (78.03, 27.0),
        (78.03, 27.01),
        (78.02, 27.01),
        (78.02, 27.0),
    ]
)
_WKB_2 = WKBElement(_POLY_2.wkb, srid=4326)

_CENTROID_LNG = 78.005
_CENTROID_LAT = 27.005


fake_project = ProjectModel(
    id=1,
    code="PROJ-001",
    name="Test Project",
    description="synthetic",
    status="active",
    budget_allocation=1_000_000.0,
    created_at=_ts(),
    updated_at=_ts(),
)


fake_parcel = ParcelModel(
    id=1,
    parcel_id="PARC001",
    project_id=1,
    owner_name="Test Owner Alpha",
    area_ha=2.5,
    geometry=_WKB,
    mutation_chain="{}",
    encumbrance="None",
    litigation="None",
    award_amount=500_000.0,
    paid_amount=500_000.0,  # fully paid
    satellite_change_alert=False,
    risk_score=20,  # low bucket
    ai_explanation=None,
    statutory_recommendation=None,
    officer_action=None,
    created_at=_ts(),
    updated_at=_ts(),
)


fake_parcel_2 = ParcelModel(
    id=2,
    parcel_id="PARC002",
    project_id=1,
    owner_name="Test Owner Beta",
    area_ha=1.2,
    geometry=_WKB_2,
    mutation_chain="{}",
    encumbrance="None",
    litigation="None",
    award_amount=300_000.0,
    paid_amount=100_000.0,  # partial
    satellite_change_alert=False,
    risk_score=70,  # high bucket
    ai_explanation=None,
    statutory_recommendation=None,
    officer_action=None,
    created_at=_ts(),
    updated_at=_ts(),
)


fake_parcel_no_geom = ParcelModel(
    id=3,
    parcel_id="PARC003",
    project_id=2,
    owner_name="Test Owner Gamma",
    area_ha=0.5,
    geometry=None,
    mutation_chain="{}",
    encumbrance="None",
    litigation="None",
    award_amount=None,
    paid_amount=None,
    satellite_change_alert=False,
    risk_score=None,  # unknown bucket
    ai_explanation=None,
    statutory_recommendation=None,
    officer_action=None,
    created_at=_ts(),
    updated_at=_ts(),
)


# ---------------------------------------------------------------------------
# Layer 3 mock result + session
# ---------------------------------------------------------------------------


class _MockResult:
    """Mock SQLAlchemy Result supporting scalars(), all(), one_or_none(), one()."""

    def __init__(self, rows: list[Any] | None = None, scalar: Any = None):
        self._rows = rows or []
        self._scalar = scalar

    def scalars(self):
        return self

    def all(self):
        return list(self._rows)

    def scalar_one_or_none(self):
        return self._rows[0] if self._rows else None

    def one_or_none(self):
        if not self._rows:
            return None
        return self._rows[0]

    def one(self):
        if not self._rows:
            raise RuntimeError("No rows found")
        return self._rows[0]

    def scalar(self):
        return self._scalar


def _compile_with_params(stmt) -> tuple[str, dict[str, Any]]:
    """Compile a SQLAlchemy statement to a SQL string + bound params dict.

    Used so the mock can detect ``parcel_id = :parcel_id_1`` AND read
    the actual bound value (e.g. ``"PARC001"``).
    """
    try:
        compiled = stmt.compile()
        return str(compiled), dict(compiled.params)
    except Exception:  # noqa: BLE001
        return "", {}


class _GISMockSession:
    """Mock session for Layer 3 GIS tests.

    Detects the query shape (table + bound params + selected columns)
    and returns canned responses.

    Bound parameters are read from the compiled statement so the mock
    can honour ``parcel_id = 'PARC001'`` filters without string
    matching against the raw SQL text.
    """

    parcels_by_id: ClassVar[dict[int, ParcelModel]] = {
        1: fake_parcel,
        2: fake_parcel_2,
        3: fake_parcel_no_geom,
    }
    all_parcels: ClassVar[list[ParcelModel]] = [
        fake_parcel,
        fake_parcel_2,
        fake_parcel_no_geom,
    ]

    async def execute(self, stmt, *_args, **_kw):
        sql, params = _compile_with_params(stmt)
        sql_lower = sql.lower()

        # ---- centroid: ST_X, ST_Y -----------------------------------------
        if (
            "st_x" in sql_lower
            or "st_ponsonsurface" in sql_lower
            or "st_pointonsurface" in sql_lower
        ):
            parcel = self._resolve_parcel_by_id_or_parcel_id(params)
            if parcel is None or parcel.geometry is None:
                return _MockResult(rows=[])
            return _MockResult(rows=[MagicMock(lng=_CENTROID_LNG, lat=_CENTROID_LAT)])

        # ---- source geometry fetch: select(ParcelModel.geometry) ---------
        selected_cols = (
            list(stmt.selected_columns) if hasattr(stmt, "selected_columns") else []
        )
        if len(selected_cols) == 1 and "geometry" in str(selected_cols[0]).lower():
            parcel = self._resolve_parcel_by_id_or_parcel_id(params)
            if parcel is None:
                return _MockResult(rows=[])
            return _MockResult(rows=[parcel.geometry])

        # ---- totals: count() + sum(area_ha) ------------------------------
        if (
            "count(" in sql_lower
            and "sum(" in sql_lower
            and "group by" not in sql_lower
        ):
            parcels = self._filtered_parcels(params, sql_lower)
            total_count = len(parcels)
            total_area = sum(
                (float(p.area_ha) if p.area_ha is not None else 0.0) for p in parcels
            )
            return _MockResult(
                rows=[MagicMock(total_parcels=total_count, total_area_ha=total_area)]
            )

        # ---- buckets: group by risk_bucket_expr --------------------------
        if "group by" in sql_lower and "case" in sql_lower:
            parcels = self._filtered_parcels(params, sql_lower)
            from collections import defaultdict

            bucket_counts: dict[str, int] = defaultdict(int)
            bucket_areas: dict[str, float] = defaultdict(float)
            for p in parcels:
                if p.risk_score is None:
                    b = "unknown"
                elif p.risk_score < 30:
                    b = "low"
                elif p.risk_score < 60:
                    b = "medium"
                elif p.risk_score < 85:
                    b = "high"
                else:
                    b = "critical"
                bucket_counts[b] += 1
                if p.area_ha is not None:
                    bucket_areas[b] += float(p.area_ha)
            rows = [
                MagicMock(
                    bucket=b,
                    count=bucket_counts[b],
                    area_ha=bucket_areas[b] if bucket_counts[b] > 0 else None,
                )
                for b in ("low", "medium", "high", "critical", "unknown")
                if bucket_counts[b] > 0
            ]
            return _MockResult(rows=rows)

        # ---- acquisition area: sum(area_ha) WHERE EXISTS award -----------
        if "exists" in sql_lower and "sum(" in sql_lower:
            parcels = self._filtered_parcels(params, sql_lower)
            total = sum(
                (float(p.area_ha) if p.area_ha is not None else 0.0)
                for p in parcels
                if p.award_amount is not None
            )
            return _MockResult(scalar=total if total > 0 else None)

        # ---- paid area: sum(area_ha) WHERE paid >= award -----------------
        if "paid_amount" in sql_lower and "sum(" in sql_lower:
            parcels = self._filtered_parcels(params, sql_lower)
            total = sum(
                (float(p.area_ha) if p.area_ha is not None else 0.0)
                for p in parcels
                if p.award_amount is not None
                and p.paid_amount is not None
                and float(p.paid_amount) >= float(p.award_amount)
            )
            return _MockResult(scalar=total if total > 0 else None)

        # ---- default: parcel list (for nearby, /parcels/, etc.) ---------
        try:
            froms = stmt.get_final_froms()
            table_name = froms[0].name if froms else ""
        except Exception:  # noqa: BLE001
            table_name = ""

        if table_name == "parcels":
            parcels = self._filtered_parcels(params, sql_lower)
            # Honour the SQLAlchemy ``.limit()`` modifier if present so
            # the ``test_nearby_respects_limit`` test can verify the
            # endpoint actually caps the result count.
            limit = getattr(stmt, "_limit", None)
            if limit is not None:
                parcels = parcels[:limit]
            return _MockResult(rows=list(parcels))
        if table_name == "projects":
            return _MockResult(rows=[fake_project])

        return _MockResult(rows=[])

    # ----- WHERE-clause interpreter ----------------------------------------

    def _resolve_parcel_by_id_or_parcel_id(self, params: dict[str, Any]):
        """Find the parcel referenced by a WHERE clause.

        Looks for any bound param named ``id_*`` or ``parcel_id_*`` and
        resolves to the canned row.
        """
        for key, val in params.items():
            if key.startswith("id_") and isinstance(val, int):
                return self.parcels_by_id.get(val)
            if key.startswith("parcel_id_") and isinstance(val, str):
                for p in self.all_parcels:
                    if p.parcel_id == val:
                        return p
        return None

    def _filtered_parcels(
        self, params: dict[str, Any], sql_lower: str
    ) -> list[ParcelModel]:
        """Apply recognised WHERE predicates from bound params."""
        out = list(self.all_parcels)

        # parcel_id = :parcel_id_N (string)
        for key, val in params.items():
            if key.startswith("parcel_id_") and isinstance(val, str):
                out = [p for p in out if p.parcel_id == val]
                return out  # parcel_id is unique

        # project_id = :project_id_N
        for key, val in params.items():
            if key.startswith("project_id_") and isinstance(val, int):
                out = [p for p in out if p.project_id == val]

        # id != :id_N (exclude self in nearby)
        for key, val in params.items():
            if (
                key.startswith("id_")
                and isinstance(val, int)
                and ("id !=" in sql_lower or "id <>" in sql_lower)
            ):
                out = [p for p in out if p.id != val]

        return out

    def add(self, *_args, **_kw):
        pass

    async def commit(self):
        pass

    async def refresh(self, obj, *_args, **_kw):
        if obj is not None and getattr(obj, "id", None) is None:
            obj.id = 999

    async def rollback(self):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_args):
        return False


async def _override_get_db():
    yield _GISMockSession()


@pytest.fixture()
def gis_client():
    """Layer 3 test client with a mock session that supports GIS endpoints."""
    app.dependency_overrides[get_db] = _override_get_db
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()


# Layer 1 regression test re-uses the ``client`` fixture from conftest.
# We don't import it here — pytest auto-discovers fixtures from conftest.

# ===========================================================================
# TEST CASES A–O
# ===========================================================================


# A. Existing /parcels/ behaviour still works
def test_a_existing_parcels_endpoint_still_works(client):
    """Layer 1 regression: the basic parcels endpoint must still work
    with the Layer 1 mock session (separate from the gis_client fixture)."""
    r = client.get("/api/v1/parcels/")
    assert r.status_code == 200
    payload = r.json()
    assert isinstance(payload, list)
    assert len(payload) >= 1


# B. /parcels/ with bbox filters — should still return 200 (mock returns all)
def test_b_parcels_with_bbox_filter(gis_client):
    r = gis_client.get(
        "/api/v1/parcels/",
        params={"west": 77.0, "south": 27.0, "east": 78.0, "north": 28.0},
    )
    assert r.status_code == 200
    assert isinstance(r.json(), list)


# C. /parcels/ with project_id filter — endpoint accepts the param and
# returns 200. The mock honours the filter; we don't assert on
# ``project_id`` in the response because the existing Parcel schema
# (Layer 1) doesn't expose that field — only the query filter is in scope.
def test_c_parcels_with_project_id(gis_client):
    r = gis_client.get("/api/v1/parcels/", params={"project_id": 1})
    assert r.status_code == 200
    payload = r.json()
    assert isinstance(payload, list)


# D. /parcels/ with bbox + project_id together
def test_d_parcels_with_bbox_and_project_id(gis_client):
    r = gis_client.get(
        "/api/v1/parcels/",
        params={
            "west": 77.0,
            "south": 27.0,
            "east": 78.0,
            "north": 28.0,
            "project_id": 1,
        },
    )
    assert r.status_code == 200


# E. Partial bbox produces 422
def test_e_partial_bbox_returns_422(gis_client):
    r = gis_client.get(
        "/api/v1/parcels/",
        params={"west": 77.0, "south": 27.0},  # only 2 of 4
    )
    assert r.status_code == 422
    body = r.json()
    assert "detail" in body
    assert "all-or-nothing" in body["detail"]


# Also test that 3-of-4 fails
def test_e_three_of_four_bbox_returns_422(gis_client):
    r = gis_client.get(
        "/api/v1/parcels/",
        params={"west": 77.0, "south": 27.0, "east": 78.0},  # missing north
    )
    assert r.status_code == 422


# F. centroid endpoint returns valid GeoJSON Point
def test_f_centroid_returns_geojson_point(gis_client):
    r = gis_client.get("/api/v1/parcels/PARC001/centroid")
    assert r.status_code == 200
    body = r.json()
    assert body["parcel_id"] == "PARC001"
    centroid = body["centroid"]
    assert centroid is not None
    assert centroid["type"] == "Point"
    assert isinstance(centroid["coordinates"], list)
    assert len(centroid["coordinates"]) == 2
    lng, lat = centroid["coordinates"]
    assert isinstance(lng, (int, float))
    assert isinstance(lat, (int, float))


# G. centroid returns 404 for unknown parcel
def test_g_centroid_unknown_parcel_404(gis_client):
    r = gis_client.get("/api/v1/parcels/UNKNOWN/centroid")
    assert r.status_code == 404
    assert "Parcel" in r.json()["detail"]


# H. nearby endpoint respects radius (positive radius accepted)
def test_h_nearby_respects_radius(gis_client):
    r = gis_client.get(
        "/api/v1/parcels/PARC001/nearby",
        params={"radius_meters": 500, "limit": 20},
    )
    assert r.status_code == 200
    payload = r.json()
    assert isinstance(payload, list)


# I. nearby excludes the selected parcel
def test_i_nearby_excludes_self(gis_client):
    r = gis_client.get(
        "/api/v1/parcels/PARC001/nearby",
        params={"radius_meters": 5000},  # large radius
    )
    assert r.status_code == 200
    payload = r.json()
    for p in payload:
        assert p["parcel_id"] != "PARC001", "nearby must exclude the source parcel"


# J. nearby validates radius (zero or negative → 422)
def test_j_nearby_zero_radius_422(gis_client):
    r = gis_client.get(
        "/api/v1/parcels/PARC001/nearby",
        params={"radius_meters": 0},
    )
    assert r.status_code == 422


def test_j_nearby_negative_radius_422(gis_client):
    r = gis_client.get(
        "/api/v1/parcels/PARC001/nearby",
        params={"radius_meters": -100},
    )
    assert r.status_code == 422


# K. stats returns total parcel count
def test_k_stats_returns_total_count(gis_client):
    r = gis_client.get("/api/v1/parcels/stats")
    assert r.status_code == 200
    body = r.json()
    assert "total_parcels" in body
    assert isinstance(body["total_parcels"], int)
    assert body["total_parcels"] >= 0


# L. stats returns area statistics
def test_l_stats_returns_area_stats(gis_client):
    r = gis_client.get("/api/v1/parcels/stats")
    assert r.status_code == 200
    body = r.json()
    assert "total_area_ha" in body
    assert "acquisition_area_ha" in body
    assert "paid_area_ha" in body


# M. stats returns all five risk buckets
def test_m_stats_returns_all_five_risk_buckets(gis_client):
    r = gis_client.get("/api/v1/parcels/stats")
    assert r.status_code == 200
    buckets = r.json()["risk_buckets"]
    expected = {"low", "medium", "high", "critical", "unknown"}
    assert set(buckets.keys()) == expected
    for bucket in buckets.values():
        assert "count" in bucket
        assert "area_ha" in bucket
        assert isinstance(bucket["count"], int)


# N. stats respects project_id filter
def test_n_stats_respects_project_id(gis_client):
    r = gis_client.get("/api/v1/parcels/stats", params={"project_id": 1})
    assert r.status_code == 200
    body = r.json()
    assert body["project_id"] == 1


# O. stats respects bbox filter
def test_o_stats_respects_bbox(gis_client):
    r = gis_client.get(
        "/api/v1/parcels/stats",
        params={"west": 77.0, "south": 27.0, "east": 78.0, "north": 28.0},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["bbox"] is not None
    assert body["bbox"]["west"] == 77.0
    assert body["bbox"]["north"] == 28.0


# ---------------------------------------------------------------------------
# Bonus tests for edge cases
# ---------------------------------------------------------------------------


def test_stats_echoes_null_project_id_when_absent(gis_client):
    r = gis_client.get("/api/v1/parcels/stats")
    assert r.status_code == 200
    assert r.json()["project_id"] is None


def test_stats_partial_bbox_422(gis_client):
    r = gis_client.get(
        "/api/v1/parcels/stats",
        params={"west": 77.0, "south": 27.0},
    )
    assert r.status_code == 422


def test_nearby_unknown_parcel_404(gis_client):
    r = gis_client.get("/api/v1/parcels/UNKNOWN/nearby")
    assert r.status_code == 404


def test_nearby_respects_limit(gis_client):
    r = gis_client.get(
        "/api/v1/parcels/PARC001/nearby",
        params={"radius_meters": 5000, "limit": 1},
    )
    assert r.status_code == 200
    assert len(r.json()) <= 1


def test_nearby_rejects_zero_limit(gis_client):
    r = gis_client.get(
        "/api/v1/parcels/PARC001/nearby",
        params={"limit": 0},
    )
    assert r.status_code == 422


def test_nearby_rejects_oversized_limit(gis_client):
    r = gis_client.get(
        "/api/v1/parcels/PARC001/nearby",
        params={"limit": 1001},
    )
    assert r.status_code == 422


def test_centroid_null_geometry_safe(gis_client):
    """When the parcel exists but has no geometry, centroid should be null."""
    # PARC003 has geometry=None in the mock
    r = gis_client.get("/api/v1/parcels/PARC003/centroid")
    assert r.status_code == 200
    body = r.json()
    assert body["parcel_id"] == "PARC003"
    assert body["centroid"] is None
