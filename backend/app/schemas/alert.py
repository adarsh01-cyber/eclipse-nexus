"""Pydantic schemas for the Alert model."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class AlertBase(BaseModel):
    parcel_id: int
    alert_type: str = Field(..., min_length=1, max_length=50)
    severity: str = Field("medium", max_length=20)
    description: str | None = None
    acknowledged: bool = False


class AlertCreate(AlertBase):
    pass


class AlertUpdate(BaseModel):
    acknowledged: bool | None = None


class AlertInDBBase(AlertBase):
    id: int
    triggered_at: datetime | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None

    model_config = ConfigDict(from_attributes=True)


class Alert(AlertInDBBase):
    pass
