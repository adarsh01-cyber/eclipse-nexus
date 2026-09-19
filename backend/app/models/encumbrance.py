"""Encumbrance entity — a charge against a parcel (mortgage, lien, easement)."""

from __future__ import annotations

from sqlalchemy import Column, ForeignKey, Integer, Numeric, String, Text, text
from sqlalchemy.orm import relationship

from app.db.session import Base
from app.models.mixins import TimestampMixin


class Encumbrance(TimestampMixin, Base):
    """A financial or legal charge against a parcel.

    Examples: mortgage with a bank, lien by a creditor, easement granted
    to a neighbour. ``status`` is "active" by default and becomes
    "released" when cleared.
    """

    __tablename__ = "encumbrances"

    id = Column(Integer, primary_key=True, index=True)
    parcel_id = Column(
        Integer,
        ForeignKey("parcels.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    encumbrance_type = Column(
        String(50),
        nullable=False,
        index=True,
    )  # mortgage / lien / easement / restriction
    description = Column(Text)
    amount = Column(Numeric(12, 2))
    status = Column(
        String(50),
        server_default=text("'active'"),
        nullable=False,
        index=True,
    )

    # Relationship
    parcel = relationship("Parcel", back_populates="encumbrances")

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Encumbrance {self.encumbrance_type!r} ({self.status!r})>"
