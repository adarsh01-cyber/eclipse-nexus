"""Pydantic schemas for the persisted DocumentEvidence entity.

These schemas are the API response shape for the evidence endpoints
(``GET /documents/{id}/evidence``, ``/evidence/latest``, and
``GET /parcels/{parcel_id}/evidence``).

They reuse the existing ``ExtractedField`` model so the persisted
``fields`` JSONB column round-trips through the API losslessly.
"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.intelligence.models import ExtractedField


class DocumentEvidenceResponse(BaseModel):
    """API response shape for a single persisted evidence record."""

    id: int = Field(..., description="DocumentEvidence.id (PK)")
    document_id: int = Field(..., description="FK to documents.id")
    parcel_id: int = Field(..., description="FK to parcels.id")
    version: int = Field(..., ge=1, description="Per-document 1-based version number")
    document_type: str = Field(..., description="Copied from documents.document_type")
    extracted_text: str = Field(
        "", description="Full OCR text (may be empty for unsupported types)"
    )
    fields: dict[str, ExtractedField] = Field(
        default_factory=dict,
        description="Extracted fields keyed by field name (with provenance)",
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
        "mock",
        description="OCR provider used (mock / mock-fallback / pdf-text / tesseract / text-file / real-unavailable)",
    )
    extraction_version: str = Field(
        "5.3.0", description="Schema/algorithm version that produced this evidence"
    )
    extracted_at: datetime = Field(..., description="When the extraction was performed")
    created_at: datetime = Field(..., description="When this evidence row was inserted")
    updated_at: datetime = Field(
        ..., description="When this evidence row was last updated"
    )

    model_config = ConfigDict(from_attributes=True, extra="forbid")


class DocumentEvidenceListResponse(BaseModel):
    """API response shape for evidence history."""

    document_id: int
    parcel_id: int
    total: int = Field(..., ge=0, description="Total number of evidence versions")
    latest_version: int | None = Field(
        None, description="Highest version number, or None if no evidence exists"
    )
    evidence: list[DocumentEvidenceResponse] = Field(default_factory=list)

    model_config = ConfigDict(extra="forbid")


class ParcelEvidenceItem(BaseModel):
    """One item in the parcel-evidence view: latest evidence per document."""

    parcel_id: int
    document_id: int
    document_type: str
    file_ref: str = Field("", description="The document.file_ref (for traceability)")
    latest_evidence: DocumentEvidenceResponse | None = Field(
        None,
        description=(
            "The highest-version evidence record for this document, "
            "or None if no evidence has been persisted yet."
        ),
    )

    model_config = ConfigDict(extra="forbid")


class ParcelEvidenceResponse(BaseModel):
    """API response shape for GET /parcels/{parcel_id}/evidence."""

    parcel_id: int
    total_documents: int = Field(..., ge=0)
    documents_with_evidence: int = Field(..., ge=0)
    documents: list[ParcelEvidenceItem] = Field(default_factory=list)

    model_config = ConfigDict(extra="forbid")
