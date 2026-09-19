"""Award entity — the formal land-acquisition award issued by an authority."""

from __future__ import annotations

from sqlalchemy import Column, Date, ForeignKey, Integer, Numeric, String, text
from sqlalchemy.orm import relationship

from app.db.session import Base
from app.models.mixins import TimestampMixin


class Award(TimestampMixin, Base):
    """A formal acquisition award for a parcel.

    An award is the legal instrument by which the government acquires
    private land. Each award carries an award_amount and is followed by
    one or more Payments (e.g. partial disbursements).
    """

    __tablename__ = "awards"

    id = Column(Integer, primary_key=True, index=True)
    parcel_id = Column(
        Integer,
        ForeignKey("parcels.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    award_number = Column(String(100), unique=True, nullable=False, index=True)
    award_date = Column(Date, nullable=False, index=True)
    award_amount = Column(Numeric(12, 2), nullable=False)
    authority = Column(String(200))
    status = Column(
        String(50),
        server_default=text("'issued'"),
        nullable=False,
        index=True,
    )

    # Relationships
    parcel = relationship("Parcel", back_populates="awards")
    payments = relationship(
        "Payment",
        back_populates="award",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Award {self.award_number!r} {self.award_amount}>"
