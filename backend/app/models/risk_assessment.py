"""RiskAssessment entity — a snapshot risk evaluation for a Parcel."""

from __future__ import annotations

from sqlalchemy import (
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.orm import relationship

from app.db.session import Base
from app.models.mixins import TimestampMixin


class RiskAssessment(TimestampMixin, Base):
    """A point-in-time risk score for a parcel.

    Multiple assessments may exist over time (each is an immutable
    snapshot). ``risk_score`` is 0-100, ``risk_level`` is a categorical
    bucket (low / medium / high / critical).
    """

    __tablename__ = "risk_assessments"
    __table_args__ = (
        CheckConstraint(
            "risk_score >= 0 AND risk_score <= 100",
            name="ck_risk_score_range",
        ),
    )

    id = Column(Integer, primary_key=True, index=True)
    parcel_id = Column(
        Integer,
        ForeignKey("parcels.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    risk_score = Column(Integer, nullable=False)
    risk_level = Column(String(20), index=True)  # low / medium / high / critical
    explanation = Column(Text)
    assessed_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        index=True,
    )

    # Relationship
    parcel = relationship("Parcel", back_populates="risk_assessments")

    def __repr__(self) -> str:  # pragma: no cover
        return f"<RiskAssessment score={self.risk_score} {self.risk_level!r}>"
