"""LitigationCase entity — a court case that touches a parcel."""

from __future__ import annotations

from sqlalchemy import Column, Date, ForeignKey, Integer, String, Text, text
from sqlalchemy.orm import relationship

from app.db.session import Base
from app.models.mixins import TimestampMixin


class LitigationCase(TimestampMixin, Base):
    """A litigation / court case involving a parcel.

    Records the case number, court name, filing date, current status and
    a free-text summary. ``status`` is "pending" by default and may move
    to "disposed" or "withdrawn" as the case progresses.
    """

    __tablename__ = "litigation_cases"

    id = Column(Integer, primary_key=True, index=True)
    parcel_id = Column(
        Integer,
        ForeignKey("parcels.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    case_number = Column(String(100), nullable=False, index=True)
    court_name = Column(String(200))
    filed_date = Column(Date, index=True)
    status = Column(
        String(50),
        server_default=text("'pending'"),
        nullable=False,
        index=True,
    )
    summary = Column(Text)

    # Relationship
    parcel = relationship("Parcel", back_populates="litigation_cases")

    def __repr__(self) -> str:  # pragma: no cover
        return f"<LitigationCase {self.case_number!r} ({self.status!r})>"
