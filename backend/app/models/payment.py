"""Payment entity — a disbursement made against an Award."""

from __future__ import annotations

from sqlalchemy import Column, Date, ForeignKey, Integer, Numeric, String, text
from sqlalchemy.orm import relationship

from app.db.session import Base
from app.models.mixins import TimestampMixin


class Payment(TimestampMixin, Base):
    """A payment made against an acquisition award.

    An award can be settled by one or more payments (e.g. an initial
    disbursement and a final settlement). Each payment carries a unique
    payment reference, mode (RTGS/NEFT/cheque/cash), and status.
    """

    __tablename__ = "payments"

    id = Column(Integer, primary_key=True, index=True)
    award_id = Column(
        Integer,
        ForeignKey("awards.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    payment_ref = Column(String(100), unique=True, nullable=False, index=True)
    payment_date = Column(Date, nullable=False, index=True)
    amount = Column(Numeric(12, 2), nullable=False)
    payment_mode = Column(String(50))  # rtgs / neft / cheque / cash
    status = Column(
        String(50),
        server_default=text("'completed'"),
        nullable=False,
        index=True,
    )

    # Relationship
    award = relationship("Award", back_populates="payments")

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Payment {self.payment_ref!r} {self.amount}>"
