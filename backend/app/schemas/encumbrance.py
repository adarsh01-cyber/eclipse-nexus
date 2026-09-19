"""Pydantic schemas for the Encumbrance model."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class EncumbranceBase(BaseModel):
    parcel_id: int
    encumbrance_type: str = Field(..., min_length=1, max_length=50)
    description: str | None = None
    amount: float | None = Field(None, ge=0)
    status: str = Field("active", max_length=50)


class EncumbranceCreate(EncumbranceBase):
    pass


class EncumbranceInDBBase(EncumbranceBase):
    id: int
    created_at: datetime | None = None
    updated_at: datetime | None = None

    model_config = ConfigDict(from_attributes=True)


class Encumbrance(EncumbranceInDBBase):
    pass
