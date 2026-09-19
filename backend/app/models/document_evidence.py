"""DocumentEvidence entity — persisted extraction result.

A ``DocumentEvidence`` row represents ONE successful extraction of ONE
document at a specific point in time. Multiple rows per document are
allowed (one per ``version``) so historical extractions remain
traceable even after a re-extraction.

Layer 5 / Step 3 — added by migration ``0003_layer5_document_evidence``.

Schema decisions:
* ``fields`` and ``validation_errors`` are ``JSONB`` columns — they
  preserve the exact ``ExtractedField`` objects (including provenance:
  ``source_text``, ``page``) produced by the extractor. JSONB (rather
  than ``Text``) lets PostgreSQL index/query the JSON if needed in a
  future step.
* ``version`` is a per-document 1-based integer. A UNIQUE constraint
  on ``(document_id, version)`` prevents duplicate versions.
* Both ``document_id`` and ``parcel_id`` are FKs with ``CASCADE`` so
  evidence is cleaned up automatically if a document or parcel is
  deleted (matches the convention used by every other child table).
* ``extracted_at`` is the timestamp the OCR provider produced the
  text — preserved for audit. ``created_at`` / ``updated_at`` come
  from ``TimestampMixin``.

This table is WRITE-ONCE-PER-VERSION: an evidence row is never
updated after creation. Re-extraction creates a new row with a
higher ``version``.
"""

from __future__ import annotations

from sqlalchemy import (
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import relationship
from sqlalchemy.types import JSON

from app.db.session import Base
from app.models.mixins import TimestampMixin

# JSONB on PostgreSQL (the production DB), JSON on every other dialect
# (e.g. SQLite for unit tests). The storage semantics are equivalent
# for our use case: both preserve the Python dict/list structure.
JSONType = JSON().with_variant(JSONB(), "postgresql")


class DocumentEvidence(TimestampMixin, Base):
    """Persisted extraction result for a single document.

    Each row is an immutable snapshot of one extraction. To re-extract
    a document, INSERT a new row with ``version = previous + 1``;
    never UPDATE an existing row.
    """

    __tablename__ = "document_evidence"
    __table_args__ = (
        UniqueConstraint(
            "document_id",
            "version",
            name="uq_document_evidence_document_version",
        ),
    )

    id = Column(Integer, primary_key=True, index=True)
    document_id = Column(
        Integer,
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    parcel_id = Column(
        Integer,
        ForeignKey("parcels.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    version = Column(Integer, nullable=False, index=True)
    document_type = Column(String(50), nullable=False, index=True)
    extracted_text = Column(Text, nullable=False, default="")
    fields = Column(JSONType, nullable=False, default=dict)
    confidence = Column(Float, nullable=False, default=0.0)
    validation_status = Column(String(20), nullable=False, default="uncertain")
    validation_errors = Column(JSONType, nullable=False, default=list)
    provider = Column(String(50), nullable=False, default="mock")
    extraction_version = Column(String(20), nullable=False, default="5.3.0")
    extracted_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        index=True,
    )

    # Relationships (no back_populates on Document/Parcel to avoid
    # coupling those models to Layer 5; queries can still join via FK).
    document = relationship("Document", backref="evidence_records")
    parcel = relationship("Parcel", backref="evidence_records")

    def __repr__(self) -> str:  # pragma: no cover
        return (
            f"<DocumentEvidence doc={self.document_id} "
            f"v{self.version} provider={self.provider!r}>"
        )
