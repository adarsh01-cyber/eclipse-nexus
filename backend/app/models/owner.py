"""Owner entity — a person or entity that holds title to a parcel."""

from __future__ import annotations

from sqlalchemy import Column, Integer, String, Text
from sqlalchemy.orm import relationship

from app.db.session import Base
from app.models.mixins import TimestampMixin


class Owner(TimestampMixin, Base):
    """A legal owner of one or more parcels.

    An owner can be linked to multiple parcels through the ParcelOwner
    junction table, which records the share percentage and role.
    """

    __tablename__ = "owners"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(200), nullable=False, index=True)
    aadhaar_number = Column(String(20), unique=True, nullable=True, index=True)
    pan_number = Column(String(20), unique=True, nullable=True, index=True)
    phone = Column(String(20))
    email = Column(String(200))
    address = Column(Text)

    # Relationships
    parcels = relationship(
        "ParcelOwner",
        back_populates="owner",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Owner {self.name!r}>"
