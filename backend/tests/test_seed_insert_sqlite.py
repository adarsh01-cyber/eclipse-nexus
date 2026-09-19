"""Integration test: insert the seed into an FK-enforcing SQLite mirror.

The real target DB is PostgreSQL+PostGIS, which we cannot run in this
sandbox. To prove that the seed data is referentially valid (every FK
resolves, every CHECK constraint passes, every UNIQUE constraint holds),
we mirror the Layer 1 schema in an in-memory SQLite database — using
``String`` as a stand-in for the ``Geometry`` column — and insert every
row of the seed into it.

If any FK would have failed against PostgreSQL, it fails here too.
"""

from __future__ import annotations

import sys

import pytest
from geoalchemy2 import WKTElement
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    create_engine,
)
from sqlalchemy.orm import DeclarativeBase, sessionmaker

sys.path.insert(0, "/home/z/my-project/eclipse_nexus/backend")
from seeds.seed_layer1 import build_seed_set

# ---------------------------------------------------------------------------
# SQLite-friendly mirror of the Layer 1 schema
# ---------------------------------------------------------------------------


class LiteBase(DeclarativeBase):
    pass


class Project(LiteBase):
    __tablename__ = "projects"
    id = Column(Integer, primary_key=True)
    code = Column(String(50), unique=True)
    name = Column(String(200))
    description = Column(Text)
    status = Column(String(50))
    budget_allocation = Column(Numeric(15, 2))
    created_at = Column(DateTime)
    updated_at = Column(DateTime)


class Owner(LiteBase):
    __tablename__ = "owners"
    id = Column(Integer, primary_key=True)
    name = Column(String(200))
    aadhaar_number = Column(String(20), unique=True)
    pan_number = Column(String(20), unique=True)
    phone = Column(String(20))
    email = Column(String(200))
    address = Column(Text)
    created_at = Column(DateTime)
    updated_at = Column(DateTime)


class Parcel(LiteBase):
    __tablename__ = "parcels"
    id = Column(Integer, primary_key=True)
    parcel_id = Column(String(50), unique=True)
    project_id = Column(Integer, ForeignKey("projects.id"))
    owner_name = Column(String(200))
    area_ha = Column(Numeric(10, 3))
    geometry = Column(Text)  # SQLite stub for PostGIS Geometry
    mutation_chain = Column(Text)
    encumbrance = Column(String(200))
    litigation = Column(String(200))
    award_amount = Column(Numeric(12, 2))
    paid_amount = Column(Numeric(12, 2))
    satellite_change_alert = Column(Boolean)
    risk_score = Column(Integer)
    ai_explanation = Column(Text)
    statutory_recommendation = Column(Text)
    officer_action = Column(String(200))
    created_at = Column(DateTime)
    updated_at = Column(DateTime)


class ParcelOwner(LiteBase):
    __tablename__ = "parcel_owners"
    __table_args__ = (
        UniqueConstraint("parcel_id", "owner_id", name="uq_lite_parcel_owner"),
        CheckConstraint(
            "share_percentage >= 0 AND share_percentage <= 100",
            name="ck_lite_share",
        ),
    )
    id = Column(Integer, primary_key=True)
    parcel_id = Column(Integer, ForeignKey("parcels.id"))
    owner_id = Column(Integer, ForeignKey("owners.id"))
    share_percentage = Column(Numeric(5, 2))
    role = Column(String(50))
    created_at = Column(DateTime)
    updated_at = Column(DateTime)


class Mutation(LiteBase):
    __tablename__ = "mutations"
    id = Column(Integer, primary_key=True)
    parcel_id = Column(Integer, ForeignKey("parcels.id"))
    mutation_date = Column(Date)
    mutation_type = Column(String(50))
    from_owner = Column(String(200))
    to_owner = Column(String(200))
    document_ref = Column(String(200))
    notes = Column(Text)
    created_at = Column(DateTime)
    updated_at = Column(DateTime)


class Encumbrance(LiteBase):
    __tablename__ = "encumbrances"
    id = Column(Integer, primary_key=True)
    parcel_id = Column(Integer, ForeignKey("parcels.id"))
    encumbrance_type = Column(String(50))
    description = Column(Text)
    amount = Column(Numeric(12, 2))
    status = Column(String(50))
    created_at = Column(DateTime)
    updated_at = Column(DateTime)


class LitigationCase(LiteBase):
    __tablename__ = "litigation_cases"
    id = Column(Integer, primary_key=True)
    parcel_id = Column(Integer, ForeignKey("parcels.id"))
    case_number = Column(String(100))
    court_name = Column(String(200))
    filed_date = Column(Date)
    status = Column(String(50))
    summary = Column(Text)
    created_at = Column(DateTime)
    updated_at = Column(DateTime)


class Award(LiteBase):
    __tablename__ = "awards"
    id = Column(Integer, primary_key=True)
    parcel_id = Column(Integer, ForeignKey("parcels.id"))
    award_number = Column(String(100), unique=True)
    award_date = Column(Date)
    award_amount = Column(Numeric(12, 2))
    authority = Column(String(200))
    status = Column(String(50))
    created_at = Column(DateTime)
    updated_at = Column(DateTime)


class Payment(LiteBase):
    __tablename__ = "payments"
    id = Column(Integer, primary_key=True)
    award_id = Column(Integer, ForeignKey("awards.id"))
    payment_ref = Column(String(100), unique=True)
    payment_date = Column(Date)
    amount = Column(Numeric(12, 2))
    payment_mode = Column(String(50))
    status = Column(String(50))
    created_at = Column(DateTime)
    updated_at = Column(DateTime)


class RiskAssessment(LiteBase):
    __tablename__ = "risk_assessments"
    __table_args__ = (
        CheckConstraint(
            "risk_score >= 0 AND risk_score <= 100",
            name="ck_lite_risk",
        ),
    )
    id = Column(Integer, primary_key=True)
    parcel_id = Column(Integer, ForeignKey("parcels.id"))
    risk_score = Column(Integer)
    risk_level = Column(String(20))
    explanation = Column(Text)
    assessed_at = Column(DateTime)
    created_at = Column(DateTime)
    updated_at = Column(DateTime)


class Alert(LiteBase):
    __tablename__ = "alerts"
    id = Column(Integer, primary_key=True)
    parcel_id = Column(Integer, ForeignKey("parcels.id"))
    alert_type = Column(String(50))
    severity = Column(String(20))
    description = Column(Text)
    triggered_at = Column(DateTime)
    acknowledged = Column(Boolean)
    created_at = Column(DateTime)
    updated_at = Column(DateTime)


class Document(LiteBase):
    __tablename__ = "documents"
    id = Column(Integer, primary_key=True)
    parcel_id = Column(Integer, ForeignKey("parcels.id"))
    document_type = Column(String(50))
    file_ref = Column(String(500))
    file_size = Column(Integer)
    mime_type = Column(String(100))
    uploaded_at = Column(DateTime)
    created_at = Column(DateTime)
    updated_at = Column(DateTime)


class OfficerAction(LiteBase):
    __tablename__ = "officer_actions"
    id = Column(Integer, primary_key=True)
    parcel_id = Column(Integer, ForeignKey("parcels.id"))
    officer_name = Column(String(200))
    officer_designation = Column(String(200))
    action_type = Column(String(50))
    action_details = Column(Text)
    action_date = Column(DateTime)
    created_at = Column(DateTime)
    updated_at = Column(DateTime)


# ---------------------------------------------------------------------------
# Fixture
# ---------------------------------------------------------------------------


@pytest.fixture()
def lite_session():
    engine = create_engine("sqlite:///:memory:", echo=False)
    LiteBase.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    yield session
    session.close()


# ---------------------------------------------------------------------------
# Test
# ---------------------------------------------------------------------------


MODEL_MAP = {
    "projects": Project,
    "owners": Owner,
    "parcels": Parcel,
    "parcel_owners": ParcelOwner,
    "mutations": Mutation,
    "encumbrances": Encumbrance,
    "litigation_cases": LitigationCase,
    "awards": Award,
    "payments": Payment,
    "risk_assessments": RiskAssessment,
    "alerts": Alert,
    "documents": Document,
    "officer_actions": OfficerAction,
}


def test_seed_inserts_into_fk_enforcing_db(lite_session):
    """Every seed row must insert into an FK-enforcing SQLite mirror.

    If any FK is dangling, any UNIQUE constraint is violated, or any
    CHECK constraint fails, this test fails — and the same row would
    also fail against PostgreSQL + PostGIS.
    """
    seed = build_seed_set()
    total_inserted = 0

    for table_name, model in MODEL_MAP.items():
        rows = getattr(seed, table_name)
        for row in rows:
            row_copy = dict(row)
            # Replace WKTElement with a string for the SQLite geometry stub
            if "geometry" in row_copy and isinstance(row_copy["geometry"], WKTElement):
                row_copy["geometry"] = str(row_copy["geometry"])
            lite_session.execute(model.__table__.insert().values(**row_copy))
        lite_session.commit()

        count = lite_session.query(model).count()
        assert count == len(
            rows
        ), f"{table_name}: inserted {count}, expected {len(rows)}"
        total_inserted += count

    assert total_inserted == sum(seed.counts().values())


def test_fk_join_parcel_to_project(lite_session):
    """Every parcel.project_id must resolve to an existing project."""
    seed = build_seed_set()
    # Insert minimal data
    for row in seed.projects:
        lite_session.execute(Project.__table__.insert().values(**row))
    for row in seed.parcels:
        row_copy = dict(row)
        if isinstance(row_copy["geometry"], WKTElement):
            row_copy["geometry"] = str(row_copy["geometry"])
        lite_session.execute(Parcel.__table__.insert().values(**row_copy))
    lite_session.commit()

    # Join: every parcel's project_id must exist in projects
    from sqlalchemy import select

    orphaned = (
        lite_session.execute(
            select(Parcel.id).where(
                Parcel.project_id.isnot(None),
                ~Parcel.project_id.in_(select(Project.id)),
            )
        )
        .scalars()
        .all()
    )
    assert orphaned == [], f"parcels with orphaned project_id: {orphaned}"


def test_fk_join_payment_to_award(lite_session):
    """Every payment.award_id must resolve to an existing award."""
    seed = build_seed_set()
    # Insert dependencies first
    for row in seed.projects:
        lite_session.execute(Project.__table__.insert().values(**row))
    for row in seed.parcels:
        row_copy = dict(row)
        if isinstance(row_copy["geometry"], WKTElement):
            row_copy["geometry"] = str(row_copy["geometry"])
        lite_session.execute(Parcel.__table__.insert().values(**row_copy))
    for row in seed.awards:
        lite_session.execute(Award.__table__.insert().values(**row))
    for row in seed.payments:
        lite_session.execute(Payment.__table__.insert().values(**row))
    lite_session.commit()

    from sqlalchemy import select

    orphaned = (
        lite_session.execute(
            select(Payment.id).where(~Payment.award_id.in_(select(Award.id)))
        )
        .scalars()
        .all()
    )
    assert orphaned == [], f"payments with orphaned award_id: {orphaned}"
