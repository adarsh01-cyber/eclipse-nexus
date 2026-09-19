"""Pydantic schemas for the Parcel model.

``geometry`` is stored as a PostGIS ``Geometry(POLYGON, 4326)`` column which
SQLAlchemy returns as a ``geoalchemy2.WKBElement``. We serialize it to a
GeoJSON dict on the way out (response models) so the API returns data that
frontend mapping libraries (Mapbox/Turf) can consume directly.
"""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_serializer

from app.schemas._shared import serialize_geometry as _serialize_geometry


class ParcelBase(BaseModel):
    parcel_id: str
    owner_name: str | None = None
    area_ha: float | None = None
    geometry: Any | None = (
        None  # GeoJSON dict on output; accepts GeoJSON string on input
    )
    mutation_chain: str | None = None
    encumbrance: str | None = None
    litigation: str | None = None
    award_amount: float | None = None
    paid_amount: float | None = None
    satellite_change_alert: bool | None = None
    risk_score: int | None = Field(None, ge=0, le=100)
    ai_explanation: str | None = None
    statutory_recommendation: str | None = None
    officer_action: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None

    @field_serializer("geometry")
    def _serialize_geometry_field(self, value: Any) -> Any:
        return _serialize_geometry(value)


class ParcelCreate(ParcelBase):
    pass


class ParcelUpdate(ParcelBase):
    pass


class ParcelInDBBase(ParcelBase):
    id: int

    model_config = ConfigDict(from_attributes=True)


class Parcel(ParcelInDBBase):
    pass
