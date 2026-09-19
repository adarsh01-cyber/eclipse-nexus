"""Document entity — an uploaded file attached to a Parcel."""

from __future__ import annotations

from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, func
from sqlalchemy.orm import relationship

from app.db.session import Base
from app.models.mixins import TimestampMixin


class Document(TimestampMixin, Base):
    """A document attached to a parcel.

    The actual file bytes are stored in object storage (MinIO in this
    stack); this table stores the metadata and the object key.
    """

    __tablename__ = "documents"

    id = Column(Integer, primary_key=True, index=True)
    parcel_id = Column(
        Integer,
        ForeignKey("parcels.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    document_type = Column(
        String(50),
        nullable=False,
        index=True,
    )  # title_deed / mutation_extract / award_copy / notice / other
    file_ref = Column(String(500), nullable=False)
    file_size = Column(Integer)  # bytes
    mime_type = Column(String(100))
    uploaded_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        index=True,
    )

    # Relationship
    parcel = relationship("Parcel", back_populates="documents")

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Document {self.document_type!r} {self.file_ref!r}>"
