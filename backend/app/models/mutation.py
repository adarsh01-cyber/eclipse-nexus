"""Mutation entity — a recorded change of ownership / title on a parcel."""

from __future__ import annotations

from sqlalchemy import Column, Date, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship

from app.db.session import Base
from app.models.mixins import TimestampMixin


class Mutation(TimestampMixin, Base):
    """A mutation entry in the parcel's mutation chain.

    Records a transfer of ownership (sale, inheritance, partition, gift, etc.)
    including the document reference and the from/to parties.
    """

    __tablename__ = "mutations"

    id = Column(Integer, primary_key=True, index=True)
    parcel_id = Column(
        Integer,
        ForeignKey("parcels.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    mutation_date = Column(Date, nullable=False, index=True)
    mutation_type = Column(
        String(50),
        nullable=False,
        index=True,
    )  # transfer / inheritance / sale / partition / gift
    from_owner = Column(String(200))
    to_owner = Column(String(200))
    document_ref = Column(String(200))
    notes = Column(Text)

    # Relationship
    parcel = relationship("Parcel", back_populates="mutations")

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Mutation {self.mutation_type!r} on {self.mutation_date}>"
