"""Layer 3 GIS API endpoints.

Three new read-only endpoints that turn the map into a functional
land-intelligence interface rather than a mere visualization:

    GET /api/v1/parcels/{parcel_id}/centroid
        Server-computed centroid via ``ST_PointOnSurface(geometry)``.

    GET /api/v1/parcels/{parcel_id}/nearby?radius_meters=500&limit=20
        Nearby parcels via ``ST_DWithin`` (GiST-accelerated). The
        selected parcel is excluded.

    GET /api/v1/parcels/stats?project_id=&west=&south=&east=&north=
        Aggregated statistics computed server-side via SQL/PostGIS —
        the API never loads all parcels into Python.

All endpoints use the existing async SQLAlchemy 2.x + asyncpg
architecture and the existing PostGIS geometry column + GiST index. No
new tables, no new columns, no new migrations.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from geoalchemy2 import functions as gfunc
from sqlalchemy import case, func, literal_column, null, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.endpoints.parcels import _apply_bbox_filter, _get_parcel_or_404
from app.db.session import get_db
from app.models.award import Award as AwardModel
from app.models.parcel import Parcel as ParcelModel
from app.schemas.gis import ParcelCentroid, ParcelStats, ParcelStatsBucket
from app.schemas.parcel import Parcel

router = APIRouter()


# ---------------------------------------------------------------------------
# Risk-bucket boundaries — shared with the frontend thresholds
# (0–29 low, 30–59 medium, 60–84 high, 85–100 critical, NULL → unknown)
# ---------------------------------------------------------------------------

_RISK_LEVELS = ("low", "medium", "high", "critical", "unknown")


def _risk_bucket_expr(score_col):
    """Return a SQL CASE expression that maps ``risk_score`` to a bucket."""
    return case(
        (score_col.is_(null()), "unknown"),
        (score_col < 30, "low"),
        (score_col < 60, "medium"),
        (score_col < 85, "high"),
        else_="critical",
    )


def _geojson_point(lng: float | None, lat: float | None) -> dict[str, Any] | None:
    """Build a GeoJSON Point dict from coordinates, or None if either is None."""
    if lng is None or lat is None:
        return None
    return {"type": "Point", "coordinates": [lng, lat]}


def _filtered_parcels_subquery(
    project_id: int | None,
    west: float | None,
    south: float | None,
    east: float | None,
    north: float | None,
):
    """Build a subquery selecting only ``parcels.id`` matching the filters.

    Reused by the totals, acquisition-area, paid-area and risk-bucket
    queries so all four aggregations share identical filter semantics
    (including the all-or-nothing bbox 422 validation).
    """
    stmt = select(ParcelModel.id)
    stmt = _apply_bbox_filter(stmt, west, south, east, north)
    if project_id is not None:
        stmt = stmt.where(ParcelModel.project_id == project_id)
    return stmt.subquery("filtered_parcels")


# ---------------------------------------------------------------------------
# GET /parcels/{parcel_id}/centroid
# ---------------------------------------------------------------------------


@router.get("/{parcel_id}/centroid", response_model=ParcelCentroid)
async def get_parcel_centroid(
    parcel_id: str,
    db: AsyncSession = Depends(get_db),  # noqa: B008
):
    """Return the server-computed centroid of a parcel's geometry.

    Uses ``ST_PointOnSurface`` (rather than ``ST_Centroid``) so the
    returned point is guaranteed to lie inside the polygon even for
    concave shapes.

    Returns ``centroid: null`` when the parcel has no geometry.
    """
    # Resolve the parcel first (404 if missing).
    parcel = await _get_parcel_or_404(db, parcel_id)

    # Compute the centroid in the database.
    result = await db.execute(
        select(
            gfunc.ST_X(gfunc.ST_PointOnSurface(ParcelModel.geometry)).label("lng"),
            gfunc.ST_Y(gfunc.ST_PointOnSurface(ParcelModel.geometry)).label("lat"),
        ).where(ParcelModel.id == parcel.id)
    )
    row = result.one_or_none()
    centroid = _geojson_point(
        row.lng if row else None,
        row.lat if row else None,
    )
    # ``parcel.parcel_id`` is a SQLAlchemy Column[str] at the type level;
    # at runtime it resolves to the underlying string value. Cast to
    # satisfy mypy without changing behaviour.
    return ParcelCentroid(parcel_id=str(parcel.parcel_id), centroid=centroid)


# ---------------------------------------------------------------------------
# GET /parcels/{parcel_id}/nearby
# ---------------------------------------------------------------------------


@router.get("/{parcel_id}/nearby", response_model=list[Parcel])
async def list_nearby_parcels(
    parcel_id: str,
    radius_meters: float = Query(
        500.0,
        gt=0,
        description="Search radius in metres (must be > 0).",
    ),
    limit: int = Query(20, ge=1, le=1000),
    db: AsyncSession = Depends(get_db),  # noqa: B008
):
    """Return parcels within ``radius_meters`` of the selected parcel.

    Uses PostGIS ``ST_DWithin`` against the existing GiST spatial index.
    Distances are computed in metres on the geography (spherical) domain.

    The selected parcel itself is excluded. Results are ordered by
    ascending distance.

    Returns 404 if the parcel does not exist.
    """
    parcel = await _get_parcel_or_404(db, parcel_id)

    # Fetch the source geometry once so we can use it as the right-hand
    # operand of ST_DWithin. This is a single-row fetch (PK lookup).
    src_result = await db.execute(
        select(ParcelModel.geometry).where(ParcelModel.id == parcel.id)
    )
    src_geom = src_result.scalar_one_or_none()
    if src_geom is None:
        return []  # parcel has no geometry → no neighbours

    # Cast both sides to geography so the radius is interpreted in metres.
    src_geog = gfunc.ST_GeogFromWKB(src_geom)

    stmt = (
        select(ParcelModel)
        .where(
            gfunc.ST_DWithin(
                gfunc.ST_GeogFromWKB(ParcelModel.geometry),
                src_geog,
                radius_meters,
            ),
            ParcelModel.id != parcel.id,  # exclude self
        )
        .order_by(
            gfunc.ST_Distance(
                gfunc.ST_GeogFromWKB(ParcelModel.geometry),
                src_geog,
            ).asc(),
        )
        .limit(limit)
    )
    result = await db.execute(stmt)
    return result.scalars().all()


# ---------------------------------------------------------------------------
# GET /parcels/stats
# ---------------------------------------------------------------------------


@router.get("/stats", response_model=ParcelStats)
async def get_parcel_stats(
    project_id: int | None = Query(None, description="Filter by project id"),
    west: float | None = Query(None, description="Viewport west longitude"),
    south: float | None = Query(None, description="Viewport south latitude"),
    east: float | None = Query(None, description="Viewport east longitude"),
    north: float | None = Query(None, description="Viewport north latitude"),
    db: AsyncSession = Depends(get_db),  # noqa: B008
):
    """Return aggregated parcel statistics computed server-side.

    All filters (``project_id``, bbox) use the same semantics as
    ``GET /api/v1/parcels/``. Bbox params are all-or-nothing.

    Statistics are computed via SQL/PostGIS aggregation — the API never
    loops over all parcels in Python.
    """
    # Build the filtered-id subquery once; all four aggregations below
    # use it as their predicate source so filter semantics are identical.
    filtered_ids = _filtered_parcels_subquery(project_id, west, south, east, north)

    # ---- Total count + total area --------------------------------------
    totals_stmt = (
        select(
            func.count(literal_column("*")).label("total_parcels"),
            func.sum(ParcelModel.area_ha).label("total_area_ha"),
        )
        .select_from(ParcelModel)
        .where(ParcelModel.id.in_(select(filtered_ids.c.id)))
    )

    # ---- Acquisition area (parcels that have at least one award) -------
    has_award = (
        select(AwardModel.parcel_id)
        .where(AwardModel.parcel_id == ParcelModel.id)
        .exists()
    )
    acquisition_stmt = (
        select(func.sum(ParcelModel.area_ha))
        .select_from(ParcelModel)
        .where(ParcelModel.id.in_(select(filtered_ids.c.id)))
        .where(has_award)
    )

    # ---- Paid area (parcels where paid_amount >= award_amount) ---------
    paid_stmt = (
        select(func.sum(ParcelModel.area_ha))
        .select_from(ParcelModel)
        .where(ParcelModel.id.in_(select(filtered_ids.c.id)))
        .where(ParcelModel.award_amount.isnot(None))
        .where(ParcelModel.paid_amount >= ParcelModel.award_amount)
    )

    # ---- Risk buckets (grouped by computed bucket label) ---------------
    bucket_col = _risk_bucket_expr(ParcelModel.risk_score)
    buckets_stmt = (
        select(
            bucket_col.label("bucket"),
            func.count().label("count"),
            func.sum(ParcelModel.area_ha).label("area_ha"),
        )
        .select_from(ParcelModel)
        .where(ParcelModel.id.in_(select(filtered_ids.c.id)))
        .group_by(bucket_col)
    )

    totals_result = await db.execute(totals_stmt)
    totals_row = totals_result.one()
    acquisition_area = (await db.execute(acquisition_stmt)).scalar()
    paid_area = (await db.execute(paid_stmt)).scalar()
    buckets_result = await db.execute(buckets_stmt)
    bucket_rows = buckets_result.all()

    # Build the buckets dict — ensure all five keys are present even when
    # a bucket has zero parcels (GROUP BY won't emit empty buckets).
    bucket_dict: dict[str, ParcelStatsBucket] = {
        level: ParcelStatsBucket(count=0, area_ha=None) for level in _RISK_LEVELS
    }
    for b_row in bucket_rows:
        # ``b_row`` is a SQLAlchemy Row with ``.bucket``, ``.count`` and
        # ``.area_ha`` labels. Use getattr to access them safely.
        bucket_name: str = str(getattr(b_row, "bucket", None))
        count_val = getattr(b_row, "count", 0)
        area_val = getattr(b_row, "area_ha", None)
        bucket_count = int(count_val) if count_val is not None else 0
        bucket_dict[bucket_name] = ParcelStatsBucket(
            count=bucket_count,
            area_ha=float(area_val) if area_val is not None else None,
        )

    bbox_echo: dict[str, float] | None = None
    if all(v is not None for v in (west, south, east, north)):
        bbox_echo = {
            "west": float(west),  # type: ignore[arg-type]
            "south": float(south),  # type: ignore[arg-type]
            "east": float(east),  # type: ignore[arg-type]
            "north": float(north),  # type: ignore[arg-type]
        }

    return ParcelStats(
        total_parcels=totals_row.total_parcels or 0,
        total_area_ha=(
            float(totals_row.total_area_ha)
            if totals_row.total_area_ha is not None
            else None
        ),
        acquisition_area_ha=(
            float(acquisition_area) if acquisition_area is not None else None
        ),
        paid_area_ha=float(paid_area) if paid_area is not None else None,
        risk_buckets=bucket_dict,
        bbox=bbox_echo,
        project_id=project_id,
    )
