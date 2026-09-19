"""ParcelOwner junction — associates owners to parcels with share/role."""

from __future__ import annotations

from sqlalchemy import (
    CheckConstraint,
    Column,
    ForeignKey,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import relationship

from app.db.session import Base
from app.models.mixins import TimestampMixin


class ParcelOwner(TimestampMixin, Base):
    """Junction row linking a Parcel to an Owner.

    Captures the ownership share (0-100%) and the role the owner plays
    for that parcel (primary, co-owner, legitimate claimant, etc.).
    """

    __tablename__ = "parcel_owners"
    __table_args__ = (
        UniqueConstraint("parcel_id", "owner_id", name="uq_parcel_owner"),
        CheckConstraint(
            "share_percentage >= 0 AND share_percentage <= 100",
            name="ck_parcel_owner_share_range",
        ),
    )

    id = Column(Integer, primary_key=True, index=True)
    parcel_id = Column(
        Integer,
        ForeignKey("parcels.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    owner_id = Column(
        Integer,
        ForeignKey("owners.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    share_percentage = Column(
        Numeric(5, 2),
        server_default=text("100.00"),
        nullable=False,
    )
    role = Column(
        String(50),
        server_default=text("'primary'"),
        nullable=False,
    )

    # Relationships
    parcel = relationship("Parcel", back_populates="owners")
    owner = relationship("Owner", back_populates="parcels")

    def __repr__(self) -> str:  # pragma: no cover
        return f"<ParcelOwner parcel_id={self.parcel_id} owner_id={self.owner_id}>"
