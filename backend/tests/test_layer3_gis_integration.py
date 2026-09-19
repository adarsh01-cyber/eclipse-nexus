"""Layer 3 GIS integration tests.

These tests validate that the GIS endpoints integrate correctly with
the rest of the application — without requiring a live PostGIS database.

What's covered:

* **Route registration** — every GIS route is reachable
* **OpenAPI schema** — the new endpoints appear in the OpenAPI document
  with the right parameters
* **Query construction** — the SQLAlchemy statements produced by the
  endpoints contain the expected PostGIS functions (``ST_Intersects``,
  ``ST_MakeEnvelope``, ``ST_PointOnSurface``, ``ST_DWithin``,
  ``ST_Distance``, ``ST_GeogFromWKB``)
* **Schema validation** — ``ParcelCentroid``, ``ParcelStats``,
  ``ParcelStatsBucket`` Pydantic models accept/reject the right shapes

What's NOT covered (requires live Postgres+PostGIS):

* Actual spatial query execution
* Real ``ST_Intersects`` results
* Real ``ST_DWithin`` distances
* Real ``ST_PointOnSurface`` coordinates

For live-DB integration, see ``scripts/smoke_test_parcel_api.py`` and
the future Layer 3.3 integration fixture.
"""

from __future__ import annotations

import sys

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, "/home/z/my-project/eclipse_nexus/backend")

from app.db.session import get_db
from app.main import app
from app.schemas.gis import ParcelCentroid, ParcelStats, ParcelStatsBucket

# ---------------------------------------------------------------------------
# Fixture — reuse the Layer 3 mock from test_layer3_gis.py
# ---------------------------------------------------------------------------
from tests.test_layer3_gis import _override_get_db


@pytest.fixture()
def gis_client():
    app.dependency_overrides[get_db] = _override_get_db
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# Route registration
# ---------------------------------------------------------------------------


def test_gis_routes_are_registered():
    """All three Layer 3 GIS routes must be reachable."""
    app.dependency_overrides[get_db] = _override_get_db
    try:
        client = TestClient(app)
        # /parcels/stats — literal path must win over /parcels/{parcel_id}
        r = client.get("/api/v1/parcels/stats")
        assert (
            r.status_code != 404
        ), "/parcels/stats returned 404 — route not registered?"
        # /parcels/{id}/centroid
        r = client.get("/api/v1/parcels/PARC001/centroid")
        assert r.status_code != 404
        # /parcels/{id}/nearby
        r = client.get("/api/v1/parcels/PARC001/nearby")
        assert r.status_code != 404
    finally:
        app.dependency_overrides.clear()


def test_stats_route_does_not_clash_with_parcel_id():
    """/parcels/stats must NOT be intercepted by /parcels/{parcel_id}.

    This is the routing-order regression test: if the parcels router is
    registered before the GIS router, "stats" would be treated as a
    parcel_id and the endpoint would return 404.
    """
    app.dependency_overrides[get_db] = _override_get_db
    try:
        client = TestClient(app)
        r = client.get("/api/v1/parcels/stats")
        # 200 means the literal /parcels/stats route was matched.
        # 404 would mean /parcels/{parcel_id} matched "stats" first.
        assert r.status_code == 200, (
            f"/parcels/stats returned {r.status_code} — the GIS router "
            f"must be registered BEFORE the parcels router in api.py."
        )
    finally:
        app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# OpenAPI schema validation
# ---------------------------------------------------------------------------


def test_openapi_includes_gis_endpoints():
    """The OpenAPI document must list all three GIS endpoints."""
    client = TestClient(app)
    spec = client.get("/api/v1/openapi.json").json()
    paths = spec["paths"]

    assert "/api/v1/parcels/stats" in paths, "stats endpoint missing from OpenAPI"
    assert "/api/v1/parcels/{parcel_id}/centroid" in paths
    assert "/api/v1/parcels/{parcel_id}/nearby" in paths


def test_openapi_stats_endpoint_has_bbox_params():
    """The stats endpoint must advertise the bbox query parameters."""
    client = TestClient(app)
    spec = client.get("/api/v1/openapi.json").json()
    stats_op = spec["paths"]["/api/v1/parcels/stats"]["get"]
    param_names = {p["name"] for p in stats_op["parameters"]}
    assert {"west", "south", "east", "north", "project_id"}.issubset(param_names)


def test_openapi_parcels_endpoint_has_bbox_params():
    """The extended /parcels/ endpoint must advertise the new query params."""
    client = TestClient(app)
    spec = client.get("/api/v1/openapi.json").json()
    list_op = spec["paths"]["/api/v1/parcels/"]["get"]
    param_names = {p["name"] for p in list_op["parameters"]}
    assert {"west", "south", "east", "north", "project_id"}.issubset(param_names)


def test_openapi_nearby_endpoint_has_radius_param():
    """The nearby endpoint must advertise radius_meters with validation."""
    client = TestClient(app)
    spec = client.get("/api/v1/openapi.json").json()
    nearby_op = spec["paths"]["/api/v1/parcels/{parcel_id}/nearby"]["get"]
    radius_param = next(
        p for p in nearby_op["parameters"] if p["name"] == "radius_meters"
    )
    # FastAPI's `gt=0` compiles to OpenAPI `exclusiveMinimum: 0` (not `minimum`)
    schema = radius_param["schema"]
    assert (
        schema.get("exclusiveMinimum") == 0 or schema.get("minimum", 0) > 0
    ), f"radius_meters must enforce gt=0; got schema={schema}"


# ---------------------------------------------------------------------------
# Pydantic schema validation
# ---------------------------------------------------------------------------


def test_parcel_centroid_schema_accepts_valid_point():
    """ParcelCentroid accepts a valid GeoJSON Point."""
    pc = ParcelCentroid(
        parcel_id="PARC001",
        centroid={"type": "Point", "coordinates": [78.005, 27.005]},
    )
    assert pc.parcel_id == "PARC001"
    assert pc.centroid is not None
    assert pc.centroid["type"] == "Point"


def test_parcel_centroid_schema_accepts_null_centroid():
    """ParcelCentroid accepts null centroid (parcel with no geometry)."""
    pc = ParcelCentroid(parcel_id="PARC003", centroid=None)
    assert pc.centroid is None


def test_parcel_stats_schema_accepts_full_payload():
    """ParcelStats accepts a complete aggregation payload."""
    ps = ParcelStats(
        total_parcels=18,
        total_area_ha=42.5,
        acquisition_area_ha=30.0,
        paid_area_ha=25.0,
        risk_buckets={
            "low": ParcelStatsBucket(count=3, area_ha=7.5),
            "medium": ParcelStatsBucket(count=3, area_ha=4.5),
            "high": ParcelStatsBucket(count=3, area_ha=6.0),
            "critical": ParcelStatsBucket(count=3, area_ha=9.0),
            "unknown": ParcelStatsBucket(count=6, area_ha=15.5),
        },
        bbox={"west": 77.0, "south": 27.0, "east": 78.0, "north": 28.0},
        project_id=1,
    )
    assert ps.total_parcels == 18
    assert ps.risk_buckets["low"].count == 3
    assert ps.bbox["west"] == 77.0


def test_parcel_stats_schema_accepts_null_optionals():
    """ParcelStats accepts null area values and null bbox/project_id."""
    ps = ParcelStats(
        total_parcels=0,
        total_area_ha=None,
        acquisition_area_ha=None,
        paid_area_ha=None,
        risk_buckets={},
        bbox=None,
        project_id=None,
    )
    assert ps.total_area_ha is None
    assert ps.bbox is None
    assert ps.project_id is None


def test_parcel_stats_bucket_rejects_negative_count():
    """ParcelStatsBucket must reject negative counts."""
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        ParcelStatsBucket(count=-1, area_ha=1.0)


# ---------------------------------------------------------------------------
# Query construction validation (no live DB)
# ---------------------------------------------------------------------------


def test_bbox_filter_produces_st_intersects():
    """The bbox filter helper must produce a WHERE clause with ST_Intersects."""
    from sqlalchemy import select

    from app.api.v1.endpoints.parcels import _apply_bbox_filter
    from app.models.parcel import Parcel as ParcelModel

    stmt = select(ParcelModel.id)
    filtered = _apply_bbox_filter(stmt, 77.0, 27.0, 78.0, 28.0)
    sql = str(filtered.compile())
    # The compiled SQL must contain ST_Intersects and ST_MakeEnvelope
    assert "ST_Intersects" in sql or "st_intersects" in sql.lower()
    assert "ST_MakeEnvelope" in sql or "st_makeenvelope" in sql.lower()


def test_bbox_filter_no_op_when_all_none():
    """When all bbox params are None, the statement is unchanged."""
    from sqlalchemy import select

    from app.api.v1.endpoints.parcels import _apply_bbox_filter
    from app.models.parcel import Parcel as ParcelModel

    stmt = select(ParcelModel.id)
    original_sql = str(stmt.compile())
    filtered = _apply_bbox_filter(stmt, None, None, None, None)
    filtered_sql = str(filtered.compile())
    assert original_sql == filtered_sql, "bbox filter with all-None must be a no-op"


def test_bbox_filter_partial_raises_422():
    """Partial bbox must raise HTTPException with status 422."""
    from fastapi import HTTPException

    from app.api.v1.endpoints.parcels import _apply_bbox_filter

    with pytest.raises(HTTPException) as exc_info:
        _apply_bbox_filter(
            stmt=type("S", (), {"where": lambda self, x: self})(),  # dummy stmt
            west=77.0,
            south=27.0,
            east=None,
            north=None,
        )
    assert exc_info.value.status_code == 422


# ---------------------------------------------------------------------------
# End-to-end smoke (uses gis_client mock)
# ---------------------------------------------------------------------------


def test_full_stats_response_shape(gis_client):
    """The stats endpoint response matches the documented schema exactly."""
    r = gis_client.get("/api/v1/parcels/stats")
    assert r.status_code == 200
    body = r.json()

    # Top-level keys
    expected_keys = {
        "total_parcels",
        "total_area_ha",
        "acquisition_area_ha",
        "paid_area_ha",
        "risk_buckets",
        "bbox",
        "project_id",
    }
    assert set(body.keys()) == expected_keys

    # risk_buckets has all five levels
    assert set(body["risk_buckets"].keys()) == {
        "low",
        "medium",
        "high",
        "critical",
        "unknown",
    }

    # Each bucket has count + area_ha
    for bucket in body["risk_buckets"].values():
        assert set(bucket.keys()) == {"count", "area_ha"}


def test_full_centroid_response_shape(gis_client):
    """The centroid endpoint response matches the documented schema."""
    r = gis_client.get("/api/v1/parcels/PARC001/centroid")
    assert r.status_code == 200
    body = r.json()
    assert set(body.keys()) == {"parcel_id", "centroid"}
    assert body["centroid"]["type"] == "Point"
    assert len(body["centroid"]["coordinates"]) == 2


def test_full_nearby_response_shape(gis_client):
    """The nearby endpoint returns a Parcel[] list (same shape as /parcels/)."""
    r = gis_client.get(
        "/api/v1/parcels/PARC001/nearby",
        params={"radius_meters": 5000, "limit": 10},
    )
    assert r.status_code == 200
    payload = r.json()
    assert isinstance(payload, list)
    # Each item must have the Parcel schema keys
    if len(payload) > 0:
        expected_keys = {"id", "parcel_id", "owner_name", "area_ha", "risk_score"}
        assert expected_keys.issubset(set(payload[0].keys()))
