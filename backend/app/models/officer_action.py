"""OfficerAction entity — a recorded action by a field/revenue officer."""

from __future__ import annotations

from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import relationship

from app.db.session import Base
from app.models.mixins import TimestampMixin


class OfficerAction(TimestampMixin, Base):
    """An action taken by a government officer on a parcel.

    Records who did what, when. Examples: site inspection, notice issued,
    decision recorded, file forwarded. Used for audit trail as well as
    for the existing Layer-0 ``officer_action`` summary column on parcels.
    """

    __tablename__ = "officer_actions"

    id = Column(Integer, primary_key=True, index=True)
    parcel_id = Column(
        Integer,
        ForeignKey("parcels.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    officer_name = Column(String(200), nullable=False, index=True)
    officer_designation = Column(String(200))
    action_type = Column(
        String(50),
        nullable=False,
        index=True,
    )  # inspection / notice / decision / forward
    action_details = Column(Text)
    action_date = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        index=True,
    )

    # Relationship
    parcel = relationship("Parcel", back_populates="officer_actions")

    def __repr__(self) -> str:  # pragma: no cover
        return f"<OfficerAction {self.action_type!r} by {self.officer_name!r}>"
