"""Pydantic schemas for the Mutation model."""

from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field


class MutationBase(BaseModel):
    parcel_id: int
    mutation_date: date
    mutation_type: str = Field(..., min_length=1, max_length=50)
    from_owner: str | None = Field(None, max_length=200)
    to_owner: str | None = Field(None, max_length=200)
    document_ref: str | None = Field(None, max_length=200)
    notes: str | None = None


class MutationCreate(MutationBase):
    pass


class MutationInDBBase(MutationBase):
    id: int
    created_at: datetime | None = None
    updated_at: datetime | None = None

    model_config = ConfigDict(from_attributes=True)


class Mutation(MutationInDBBase):
    pass
