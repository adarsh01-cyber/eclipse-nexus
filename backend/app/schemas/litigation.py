"""Pydantic schemas for the LitigationCase model."""

from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field


class LitigationCaseBase(BaseModel):
    parcel_id: int
    case_number: str = Field(..., min_length=1, max_length=100)
    court_name: str | None = Field(None, max_length=200)
    filed_date: date | None = None
    status: str = Field("pending", max_length=50)
    summary: str | None = None


class LitigationCaseCreate(LitigationCaseBase):
    pass


class LitigationCaseInDBBase(LitigationCaseBase):
    id: int
    created_at: datetime | None = None
    updated_at: datetime | None = None

    model_config = ConfigDict(from_attributes=True)


class LitigationCase(LitigationCaseInDBBase):
    pass
