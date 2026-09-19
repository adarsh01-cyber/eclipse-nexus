"""Project entity — a land-acquisition project that groups related parcels."""

from __future__ import annotations

from sqlalchemy import Column, Integer, Numeric, String, Text, text
from sqlalchemy.orm import relationship

from app.db.session import Base
from app.models.mixins import TimestampMixin


class Project(TimestampMixin, Base):
    """A land-acquisition project.

    A project groups multiple parcels that are being acquired together for
    a single purpose (highway, rail, dam, industrial corridor, etc.).
    """

    __tablename__ = "projects"

    id = Column(Integer, primary_key=True, index=True)
    code = Column(String(50), unique=True, index=True, nullable=False)
    name = Column(String(200), nullable=False, index=True)
    description = Column(Text)
    status = Column(
        String(50),
        server_default=text("'planning'"),
        nullable=False,
        index=True,
    )
    budget_allocation = Column(Numeric(15, 2))

    # Relationships
    parcels = relationship(
        "Parcel",
        back_populates="project",
        cascade="save-update, merge",
    )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Project {self.code!r} ({self.name!r})>"
