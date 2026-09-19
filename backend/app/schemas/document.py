"""Pydantic schemas for the Document model."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class DocumentBase(BaseModel):
    parcel_id: int
    document_type: str = Field(..., min_length=1, max_length=50)
    file_ref: str = Field(..., min_length=1, max_length=500)
    file_size: int | None = Field(None, ge=0)
    mime_type: str | None = Field(None, max_length=100)


class DocumentCreate(DocumentBase):
    pass


class DocumentInDBBase(DocumentBase):
    id: int
    uploaded_at: datetime | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None

    model_config = ConfigDict(from_attributes=True)


class Document(DocumentInDBBase):
    pass
