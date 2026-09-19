"""Pydantic schemas for the Owner model."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class OwnerBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    aadhaar_number: str | None = Field(None, max_length=20)
    pan_number: str | None = Field(None, max_length=20)
    phone: str | None = Field(None, max_length=20)
    email: EmailStr | None = None
    address: str | None = None


class OwnerCreate(OwnerBase):
    pass


class OwnerUpdate(OwnerBase):
    pass


class OwnerInDBBase(OwnerBase):
    id: int
    created_at: datetime | None = None
    updated_at: datetime | None = None

    model_config = ConfigDict(from_attributes=True)


class Owner(OwnerInDBBase):
    pass
