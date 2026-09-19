"""Pydantic schemas for Award and Payment models."""

from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field

# ---------------------------------------------------------------------------
# Award
# ---------------------------------------------------------------------------


class AwardBase(BaseModel):
    parcel_id: int
    award_number: str = Field(..., min_length=1, max_length=100)
    award_date: date
    award_amount: float = Field(..., ge=0)
    authority: str | None = Field(None, max_length=200)
    status: str = Field("issued", max_length=50)


class AwardCreate(AwardBase):
    pass


class AwardInDBBase(AwardBase):
    id: int
    created_at: datetime | None = None
    updated_at: datetime | None = None

    model_config = ConfigDict(from_attributes=True)


class Award(AwardInDBBase):
    pass


# ---------------------------------------------------------------------------
# Payment
# ---------------------------------------------------------------------------


class PaymentBase(BaseModel):
    award_id: int
    payment_ref: str = Field(..., min_length=1, max_length=100)
    payment_date: date
    amount: float = Field(..., ge=0)
    payment_mode: str | None = Field(None, max_length=50)
    status: str = Field("completed", max_length=50)


class PaymentCreate(PaymentBase):
    pass


class PaymentInDBBase(PaymentBase):
    id: int
    created_at: datetime | None = None
    updated_at: datetime | None = None

    model_config = ConfigDict(from_attributes=True)


class Payment(PaymentInDBBase):
    pass
