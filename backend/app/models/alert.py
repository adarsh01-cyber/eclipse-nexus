"""Alert entity — an automated signal that needs officer attention."""

from __future__ import annotations

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.orm import relationship

from app.db.session import Base
from app.models.mixins import TimestampMixin


class Alert(TimestampMixin, Base):
    """An alert triggered against a parcel.

    Examples: satellite change detected, boundary dispute filed,
    encroachment reported. Alerts have a severity, an optional
    acknowledgement flag, and a triggered_at timestamp.
    """

    __tablename__ = "alerts"

    id = Column(Integer, primary_key=True, index=True)
    parcel_id = Column(
        Integer,
        ForeignKey("parcels.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    alert_type = Column(
        String(50),
        nullable=False,
        index=True,
    )  # satellite_change / boundary_dispute / encroachment
    severity = Column(
        String(20),
        server_default=text("'medium'"),
        nullable=False,
        index=True,
    )  # low / medium / high / critical
    description = Column(Text)
    triggered_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        index=True,
    )
    acknowledged = Column(
        Boolean,
        server_default=text("false"),
        nullable=False,
    )

    # Relationship
    parcel = relationship("Parcel", back_populates="alerts")

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Alert {self.alert_type!r} {self.severity!r}>"
