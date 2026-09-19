"""Pydantic models for Document Intelligence extraction results.

These are pure data containers — no database interaction. The extraction
service produces these, and the API layer returns them to the caller.
"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class ExtractedField(BaseModel):
    """A single extracted field with provenance."""

    field_name: str = Field(..., description="Name of the extracted field")
    field_value: str | bool | float | None = Field(
        None, description="Extracted value (may be None if not found)"
    )
    confidence: float = Field(
        ..., ge=0.0, le=1.0, description="Extraction confidence 0.0-1.0"
    )
    source_text: str | None = Field(
        None, description="The text snippet from which the value was extracted"
    )
    page: int | None = Field(
        None, description="Page number where the field was found (if known)"
    )

    model_config = ConfigDict(extra="forbid")


class ExtractionResult(BaseModel):
    """Full extraction result for a document."""

    document_id: int = Field(..., description="The Document.id")
    document_type: str = Field(
        ..., description="The document_type from the Document model"
    )
    parcel_id: int = Field(..., description="The parcel this document belongs to")
    extracted_text: str = Field(
        "", description="Full extracted text (may be empty for unsupported types)"
    )
    fields: dict[str, ExtractedField] = Field(
        default_factory=dict, description="Extracted fields keyed by field name"
    )
    confidence: float = Field(
        ..., ge=0.0, le=1.0, description="Overall extraction confidence"
    )
    validation_status: str = Field(
        "uncertain", description="valid / invalid / incomplete / uncertain"
    )
    validation_errors: list[str] = Field(
        default_factory=list, description="Validation error descriptions"
    )
    provider: str = Field(
        "mock", description="OCR provider used (mock / tesseract / cloud)"
    )
    extracted_at: datetime = Field(..., description="When the extraction was performed")

    model_config = ConfigDict(extra="forbid")


class ExtractionResultResponse(BaseModel):
    """API response shape for extraction endpoints."""

    document_id: int
    parcel_id: int
    document_type: str
    file_ref: str
    extracted_text: str
    fields: dict[str, ExtractedField]
    confidence: float
    validation_status: str
    validation_errors: list[str]
    provider: str
    extracted_at: datetime

    model_config = ConfigDict(extra="forbid")
