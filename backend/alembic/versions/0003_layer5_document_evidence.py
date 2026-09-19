"""Layer 5 / Step 3 — document_evidence table.

Adds ONE new table ``document_evidence`` that persists Document
Intelligence extraction results. Each row is an immutable snapshot of
one extraction. Multiple rows per document are allowed (one per
``version``) so historical extractions remain traceable even after a
re-extraction.

The table is a pure addition — no existing table is altered, no
existing column is changed, no existing data is rewritten. Existing
Layer 1-4 tables (parcels, documents, risk_assessments, alerts,
audit_logs, ...) remain byte-for-byte identical.

Schema:
* id                — PK
* document_id       — FK → documents.id (CASCADE)
* parcel_id         — FK → parcels.id (CASCADE)
* version           — per-document 1-based integer
* document_type     — copied from documents.document_type (denormalized for query convenience)
* extracted_text    — the full OCR text
* fields            — JSONB: the exact ExtractedField objects (incl. provenance)
* confidence        — overall extraction confidence 0.0-1.0
* validation_status — valid / invalid / incomplete / uncertain
* validation_errors — JSONB: list of error strings
* provider          — OCR provider name (mock / pdf-text / tesseract / ...)
* extraction_version — schema/algorithm version (currently "5.3.0")
* extracted_at      — when the extraction was performed
* created_at        — TimestampMixin
* updated_at        — TimestampMixin

Indexes:
* ix_document_evidence_document_id  (FK lookups)
* ix_document_evidence_parcel_id    (parcel view)
* ix_document_evidence_version      (range scans)
* ix_document_evidence_extracted_at  (recency sort)
* uq_document_evidence_document_version  (no duplicate versions per document)

Revision ID: 0003
Revises: 0002
Create Date: 2026-09-18 00:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "document_evidence",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "document_id",
            sa.Integer(),
            sa.ForeignKey("documents.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column(
            "parcel_id",
            sa.Integer(),
            sa.ForeignKey("parcels.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column("version", sa.Integer(), nullable=False, index=True),
        sa.Column("document_type", sa.String(50), nullable=False, index=True),
        sa.Column("extracted_text", sa.Text(), nullable=False, server_default=""),
        sa.Column(
            "fields",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column(
            "confidence",
            sa.Float(),
            nullable=False,
            server_default="0.0",
        ),
        sa.Column(
            "validation_status",
            sa.String(20),
            nullable=False,
            server_default="uncertain",
        ),
        sa.Column(
            "validation_errors",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column(
            "provider",
            sa.String(50),
            nullable=False,
            server_default="mock",
        ),
        sa.Column(
            "extraction_version",
            sa.String(20),
            nullable=False,
            server_default="5.3.0",
        ),
        sa.Column(
            "extracted_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
            index=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.UniqueConstraint(
            "document_id",
            "version",
            name="uq_document_evidence_document_version",
        ),
        sa.CheckConstraint(
            "confidence >= 0.0 AND confidence <= 1.0",
            name="ck_document_evidence_confidence_range",
        ),
        sa.CheckConstraint(
            "version >= 1",
            name="ck_document_evidence_version_positive",
        ),
    )


def downgrade() -> None:
    op.drop_table("document_evidence")
