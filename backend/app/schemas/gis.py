"""Pydantic schemas for the Layer 3 GIS endpoints.

These schemas cover the three new read-only endpoints added in Layer 3:

* ``GET /api/v1/parcels/{parcel_id}/centroid`` → ``ParcelCentroid``
* ``GET /api/v1/parcels/{parcel_id}/nearby``   → re-uses the existing ``Parcel`` schema
* ``GET /api/v1/parcels/stats``                → ``ParcelStats``

The existing ``Parcel`` response schema from ``app.schemas.parcel`` is
reused for the ``nearby`` endpoint so the response shape matches
``GET /api/v1/parcels/`` exactly — no duplication.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

# ---------------------------------------------------------------------------
# Centroid
# ---------------------------------------------------------------------------


class ParcelCentroid(BaseModel):
    """Server-computed centroid for a parcel (``ST_PointOnSurface``)."""

    parcel_id: str
    centroid: dict[str, Any] | None = Field(
        default=None,
        description="GeoJSON Point geometry, or null when the parcel has no geometry.",
    )


# ---------------------------------------------------------------------------
# Stats
# ---------------------------------------------------------------------------


class ParcelStatsBucket(BaseModel):
    """One risk-bucket row inside ``ParcelStats.risk_buckets``."""

    count: int = Field(..., ge=0)
    area_ha: float | None = Field(None, ge=0)


class ParcelStats(BaseModel):
    """Aggregated statistics for the parcels matching a filter.

    All values are computed server-side via SQL/PostGIS aggregation —
    the API never loads all parcels into Python to compute them.
    """

    total_parcels: int = Field(..., ge=0)
    total_area_ha: float | None = Field(None, ge=0)
    acquisition_area_ha: float | None = Field(None, ge=0)
    paid_area_ha: float | None = Field(None, ge=0)
    risk_buckets: dict[str, ParcelStatsBucket]
    # Echo back the filter context so the caller can confirm what was
    # actually queried. ``bbox`` is ``{west, south, east, north}`` or null.
    bbox: dict[str, float] | None = None
    project_id: int | None = None

    model_config = ConfigDict(from_attributes=True)
