"""Parcel entity — the central unit of land being acquired.

The ``parcels`` table retains its original denormalized summary columns
(``owner_name``, ``mutation_chain``, ``encumbrance``, etc.) for backward
compatibility with the existing Layer-0 API. The normalized data lives
in the related tables (Owner, Mutation, Encumbrance, ...) — those are
written by future layers; the summary columns can be refreshed by triggers
or by application code as records change.

Timestamps (``created_at`` / ``updated_at``) are upgraded from the Layer-0
``Date`` type to ``DateTime(timezone=True)`` via migration 0002 so the
audit-grade timestamping required by Layer 1 works correctly.
"""

from __future__ import annotations

from geoalchemy2 import Geometry
from sqlalchemy import Boolean, Column, ForeignKey, Integer, Numeric, String, Text, text
from sqlalchemy.orm import relationship

from app.db.session import Base
from app.models.mixins import TimestampMixin


class Parcel(TimestampMixin, Base):
    __tablename__ = "parcels"

    id = Column(Integer, primary_key=True, index=True)
    parcel_id = Column(String(50), unique=True, index=True, nullable=False)

    # Project association (nullable for backward compatibility with seeded rows).
    project_id = Column(
        Integer,
        ForeignKey("projects.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    # Denormalized summary columns (kept for Layer-0 API compatibility).
    owner_name = Column(String(200))
    area_ha = Column(Numeric(10, 3))
    geometry = Column(Geometry("POLYGON", srid=4326))
    mutation_chain = Column(Text)  # JSON string for demo
    encumbrance = Column(String(200))
    litigation = Column(String(200))
    award_amount = Column(Numeric(12, 2))
    paid_amount = Column(Numeric(12, 2))
    satellite_change_alert = Column(
        Boolean,
        server_default=text("false"),
        nullable=False,
    )
    risk_score = Column(Integer)  # 0-100
    ai_explanation = Column(Text)
    statutory_recommendation = Column(Text)
    officer_action = Column(String(200))

    # ----- Relationships ---------------------------------------------------
    project = relationship("Project", back_populates="parcels")

    owners = relationship(
        "ParcelOwner",
        back_populates="parcel",
        cascade="all, delete-orphan",
    )
    mutations = relationship(
        "Mutation",
        back_populates="parcel",
        cascade="all, delete-orphan",
    )
    encumbrances = relationship(
        "Encumbrance",
        back_populates="parcel",
        cascade="all, delete-orphan",
    )
    litigation_cases = relationship(
        "LitigationCase",
        back_populates="parcel",
        cascade="all, delete-orphan",
    )
    awards = relationship(
        "Award",
        back_populates="parcel",
        cascade="all, delete-orphan",
    )
    risk_assessments = relationship(
        "RiskAssessment",
        back_populates="parcel",
        cascade="all, delete-orphan",
    )
    alerts = relationship(
        "Alert",
        back_populates="parcel",
        cascade="all, delete-orphan",
    )
    documents = relationship(
        "Document",
        back_populates="parcel",
        cascade="all, delete-orphan",
    )
    officer_actions = relationship(
        "OfficerAction",
        back_populates="parcel",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Parcel {self.parcel_id!r}>"
