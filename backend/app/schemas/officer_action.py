"""Pydantic schemas for the OfficerAction model."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class OfficerActionBase(BaseModel):
    parcel_id: int
    officer_name: str = Field(..., min_length=1, max_length=200)
    officer_designation: str | None = Field(None, max_length=200)
    action_type: str = Field(..., min_length=1, max_length=50)
    action_details: str | None = None


class OfficerActionCreate(OfficerActionBase):
    pass


class OfficerActionInDBBase(OfficerActionBase):
    id: int
    action_date: datetime | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None

    model_config = ConfigDict(from_attributes=True)


class OfficerAction(OfficerActionInDBBase):
    pass
