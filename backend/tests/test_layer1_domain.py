"""Layer 1 domain-model tests.

These tests verify the **schema and relationship wiring** of the Layer 1
domain model without requiring a live Postgres/PostGIS instance. They
inspect ``Base.metadata`` directly (table count, FK count, constraints,
indexes, relationship configuration) so they run in milliseconds and do
not need Docker.

For live-DB integration tests, see ``smoke_test_parcel_api.py`` at the
project root (Layer 0 contract test) — those will need to be extended
with live-DB fixtures in Layer 1.3.
"""

from __future__ import annotations

import pytest
from sqlalchemy import inspect

from app.models import (
    Alert,
    AuditLog,
    Award,
    Base,
    Document,
    Encumbrance,
    LitigationCase,
    Mutation,
    OfficerAction,
    Owner,
    Parcel,
    ParcelOwner,
    Payment,
    Project,
    RiskAssessment,
    TimestampMixin,
)

# ---------------------------------------------------------------------------
# Counts and registration
# ---------------------------------------------------------------------------

EXPECTED_TABLES = {
    "projects",
    "parcels",
    "owners",
    "parcel_owners",
    "mutations",
    "encumbrances",
    "litigation_cases",
    "awards",
    "payments",
    "risk_assessments",
    "alerts",
    "documents",
    "officer_actions",
    "audit_logs",
    # Layer 5 / Step 3 — persisted extraction evidence
    "document_evidence",
}


def test_all_14_tables_registered():
    """Every required entity must be registered on Base.metadata.

    Layer 5 / Step 3 adds ``document_evidence``, bringing the total
    to 15. The test name retains the original ``14`` for historical
    compatibility — the assertion is on the table SET, not the count.
    """
    actual = set(Base.metadata.tables.keys())
    assert actual == EXPECTED_TABLES, (
        f"Missing: {EXPECTED_TABLES - actual}; " f"Extra: {actual - EXPECTED_TABLES}"
    )
    assert len(actual) == 15


def test_imports_expose_all_entities():
    """The package __init__ exposes all entities by name."""
    from app.models import (  # noqa: F401
        Alert,
        AuditLog,
        Award,
        Document,
        DocumentEvidence,
        Encumbrance,
        LitigationCase,
        Mutation,
        OfficerAction,
        Owner,
        Parcel,
        ParcelOwner,
        Payment,
        Project,
        RiskAssessment,
    )


# ---------------------------------------------------------------------------
# Primary keys
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "model,table",
    [
        (Project, "projects"),
        (Parcel, "parcels"),
        (Owner, "owners"),
        (ParcelOwner, "parcel_owners"),
        (Mutation, "mutations"),
        (Encumbrance, "encumbrances"),
        (LitigationCase, "litigation_cases"),
        (Award, "awards"),
        (Payment, "payments"),
        (RiskAssessment, "risk_assessments"),
        (Alert, "alerts"),
        (Document, "documents"),
        (OfficerAction, "officer_actions"),
        (AuditLog, "audit_logs"),
    ],
)
def test_has_integer_primary_key(model, table):
    """Every table must have an integer PK column named ``id``."""
    cols = inspect(model).columns
    assert "id" in cols, f"{table} missing 'id' column"
    pk_cols = list(inspect(model).primary_key)
    assert len(pk_cols) == 1, f"{table} should have exactly one PK column"
    assert pk_cols[0].name == "id", f"{table} PK should be 'id'"
    assert (
        "int" in pk_cols[0].type.__class__.__name__.lower()
        or "integer" in str(pk_cols[0].type).lower()
    ), f"{table}.id should be Integer, got {pk_cols[0].type}"


# ---------------------------------------------------------------------------
# Foreign keys
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "child_table,child_col,parent_table,parent_col,ondelete",
    [
        # Project -> Parcels (one-to-many)
        ("parcels", "project_id", "projects", "id", "SET NULL"),
        # Parcel -> Owners through ParcelOwner
        ("parcel_owners", "parcel_id", "parcels", "id", "CASCADE"),
        ("parcel_owners", "owner_id", "owners", "id", "CASCADE"),
        # Parcel -> Mutations
        ("mutations", "parcel_id", "parcels", "id", "CASCADE"),
        # Parcel -> Encumbrances
        ("encumbrances", "parcel_id", "parcels", "id", "CASCADE"),
        # Parcel -> LitigationCases
        ("litigation_cases", "parcel_id", "parcels", "id", "CASCADE"),
        # Parcel -> Awards
        ("awards", "parcel_id", "parcels", "id", "CASCADE"),
        # Award -> Payments
        ("payments", "award_id", "awards", "id", "CASCADE"),
        # Parcel -> RiskAssessments
        ("risk_assessments", "parcel_id", "parcels", "id", "CASCADE"),
        # Parcel -> Alerts
        ("alerts", "parcel_id", "parcels", "id", "CASCADE"),
        # Parcel -> Documents
        ("documents", "parcel_id", "parcels", "id", "CASCADE"),
        # Parcel -> OfficerActions
        ("officer_actions", "parcel_id", "parcels", "id", "CASCADE"),
    ],
)
def test_foreign_keys(child_table, child_col, parent_table, parent_col, ondelete):
    """Every required FK must exist with the correct ondelete rule."""
    table = Base.metadata.tables[child_table]
    fks = list(table.foreign_keys)
    match = [
        fk
        for fk in fks
        if fk.parent.name == child_col
        and fk.column.table.name == parent_table
        and fk.column.name == parent_col
    ]
    assert match, (
        f"No FK found: {child_table}.{child_col} -> "
        f"{parent_table}.{parent_col} (have: {[(fk.parent.name, fk.column.table.name, fk.column.name) for fk in fks]})"
    )
    assert match[0].ondelete == ondelete, (
        f"{child_table}.{child_col}: expected ondelete={ondelete!r}, "
        f"got {match[0].ondelete!r}"
    )


def test_audit_log_has_no_foreign_keys():
    """AuditLog is intentionally generic — no FK."""
    table = Base.metadata.tables["audit_logs"]
    assert list(table.foreign_keys) == []


# ---------------------------------------------------------------------------
# Unique constraints
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "table,col",
    [
        ("projects", "code"),
        ("parcels", "parcel_id"),
        ("owners", "aadhaar_number"),
        ("owners", "pan_number"),
        ("awards", "award_number"),
        ("payments", "payment_ref"),
    ],
)
def test_single_column_unique_constraints(table, col):
    """Critical business identifiers must be unique."""
    t = Base.metadata.tables[table]
    col_obj = t.c[col]
    # Check via unique indexes AND unique constraints.
    # SQLAlchemy reflects UNIQUE columns as indexes with unique=True.
    assert (
        any(idx.unique and col in idx.columns for idx in t.indexes) or col_obj.unique
    ), f"{table}.{col} should be unique"


def test_parcel_owner_composite_unique():
    """(parcel_id, owner_id) must be unique together."""
    t = Base.metadata.tables["parcel_owners"]
    found = False
    for c in t.constraints:
        if c.__class__.__name__ == "UniqueConstraint":
            cols = sorted(col.name for col in c.columns)
            if cols == ["owner_id", "parcel_id"]:
                found = True
                break
    assert found, "parcel_owners should have UNIQUE (parcel_id, owner_id)"


# ---------------------------------------------------------------------------
# Check constraints (validation)
# ---------------------------------------------------------------------------


def test_parcel_owner_share_percentage_check():
    """share_percentage must be CHECK'd to 0-100."""
    t = Base.metadata.tables["parcel_owners"]
    checks = [
        c
        for c in t.constraints
        if c.__class__.__name__ == "CheckConstraint"
        and "share_percentage" in str(c.sqltext)
    ]
    assert checks, "parcel_owners should have CHECK on share_percentage"
    sqltext = str(checks[0].sqltext)
    assert "0" in sqltext and "100" in sqltext


def test_risk_assessment_score_check():
    """risk_score must be CHECK'd to 0-100."""
    t = Base.metadata.tables["risk_assessments"]
    checks = [
        c
        for c in t.constraints
        if c.__class__.__name__ == "CheckConstraint" and "risk_score" in str(c.sqltext)
    ]
    assert checks, "risk_assessments should have CHECK on risk_score"
    sqltext = str(checks[0].sqltext)
    assert "0" in sqltext and "100" in sqltext


# ---------------------------------------------------------------------------
# Indexes (FKs and lookup columns)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "table,col",
    [
        # FKs should be indexed
        ("parcels", "project_id"),
        ("parcel_owners", "parcel_id"),
        ("parcel_owners", "owner_id"),
        ("mutations", "parcel_id"),
        ("encumbrances", "parcel_id"),
        ("litigation_cases", "parcel_id"),
        ("awards", "parcel_id"),
        ("payments", "award_id"),
        ("risk_assessments", "parcel_id"),
        ("alerts", "parcel_id"),
        ("documents", "parcel_id"),
        ("officer_actions", "parcel_id"),
        # Lookup / status columns should be indexed
        ("projects", "status"),
        ("projects", "name"),
        ("awards", "status"),
        ("payments", "status"),
        ("alerts", "alert_type"),
        ("alerts", "severity"),
        ("alerts", "triggered_at"),
        ("audit_logs", "entity_type"),
        ("audit_logs", "entity_id"),
        ("audit_logs", "action"),
        ("audit_logs", "actor"),
        ("audit_logs", "created_at"),
    ],
)
def test_indexes_exist(table, col):
    """Lookup columns and FKs should be indexed."""
    t = Base.metadata.tables[table]
    indexed = any(col in idx.columns for idx in t.indexes)
    assert indexed, f"{table}.{col} should be indexed"


# ---------------------------------------------------------------------------
# Timestamps (proper DateTime with timezone)
# ---------------------------------------------------------------------------

TIMESTAMPED_TABLES = [
    "projects",
    "parcels",
    "owners",
    "parcel_owners",
    "mutations",
    "encumbrances",
    "litigation_cases",
    "awards",
    "payments",
    "risk_assessments",
    "alerts",
    "documents",
    "officer_actions",
]


@pytest.mark.parametrize("table", TIMESTAMPED_TABLES)
def test_timestamps_are_timezone_aware(table):
    """created_at and updated_at must be DateTime(timezone=True)."""
    t = Base.metadata.tables[table]
    for col_name in ("created_at", "updated_at"):
        col = t.c[col_name]
        type_obj = col.type
        assert (
            type_obj.__class__.__name__ == "DateTime"
        ), f"{table}.{col_name} should be DateTime, got {type_obj.__class__.__name__}"
        assert (
            getattr(type_obj, "timezone", False) is True
        ), f"{table}.{col_name} should be timezone=True"
        assert (
            col.server_default is not None
        ), f"{table}.{col_name} should have server_default"


def test_audit_log_has_only_created_at():
    """AuditLog is append-only — no updated_at column."""
    t = Base.metadata.tables["audit_logs"]
    assert "created_at" in t.c
    assert "updated_at" not in t.c


def test_timestamp_mixin_fields():
    """The mixin declares the right column types."""
    assert hasattr(TimestampMixin, "created_at")
    assert hasattr(TimestampMixin, "updated_at")


# ---------------------------------------------------------------------------
# PostGIS geometry
# ---------------------------------------------------------------------------


def test_parcel_geometry_is_postgis_polygon_4326():
    """parcels.geometry must be PostGIS POLYGON with SRID 4326."""
    from geoalchemy2 import Geometry

    t = Base.metadata.tables["parcels"]
    geom = t.c["geometry"]
    assert geom.type.__class__ is Geometry
    assert geom.type.geometry_type == "POLYGON"
    assert geom.type.srid == 4326


# ---------------------------------------------------------------------------
# Relationships (SQLAlchemy ORM-level)
# ---------------------------------------------------------------------------


def _relationships(model):
    """Return a dict {attr_name: target_model_name} for the model's relationships."""
    mapper = inspect(model)
    out = {}
    for rel in mapper.relationships:
        out[rel.key] = rel.mapper.class_.__name__
    return out


def test_parcel_has_relationships_to_all_children():
    """Parcel must expose relationships to all child entities."""
    rels = _relationships(Parcel)
    expected = {
        "project": "Project",
        "owners": "ParcelOwner",
        "mutations": "Mutation",
        "encumbrances": "Encumbrance",
        "litigation_cases": "LitigationCase",
        "awards": "Award",
        "risk_assessments": "RiskAssessment",
        "alerts": "Alert",
        "documents": "Document",
        "officer_actions": "OfficerAction",
    }
    for key, target in expected.items():
        assert key in rels, f"Parcel.{key} relationship missing"
        assert (
            rels[key] == target
        ), f"Parcel.{key} should point to {target}, got {rels[key]}"


def test_project_back_populates_parcels():
    rels = _relationships(Project)
    assert rels.get("parcels") == "Parcel"


def test_award_has_payments_relationship():
    """Award -> Payments relationship must be wired."""
    rels = _relationships(Award)
    assert rels.get("payments") == "Payment"


def test_payment_back_populates_award():
    rels = _relationships(Payment)
    assert rels.get("award") == "Award"


def test_parcel_owner_back_populates_both_sides():
    """ParcelOwner junction must back-populate both Parcel and Owner."""
    rels = _relationships(ParcelOwner)
    assert rels.get("parcel") == "Parcel"
    assert rels.get("owner") == "Owner"


def test_parcel_owner_cascade_delete_orphan():
    """Cascade delete-orphan should be set on Parcel.owners."""
    mapper = inspect(Parcel)
    rel = mapper.relationships["owners"]
    assert "delete" in rel.cascade or "delete-orphan" in rel.cascade


# ---------------------------------------------------------------------------
# Default values
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "table,col,expected_default",
    [
        ("projects", "status", "planning"),
        ("encumbrances", "status", "active"),
        ("litigation_cases", "status", "pending"),
        ("awards", "status", "issued"),
        ("payments", "status", "completed"),
        ("alerts", "severity", "medium"),
        ("parcel_owners", "role", "primary"),
    ],
)
def test_string_defaults(table, col, expected_default):
    """Status / role columns should have sensible defaults."""
    t = Base.metadata.tables[table]
    col_obj = t.c[col]
    sd = col_obj.server_default
    assert sd is not None, f"{table}.{col} should have a server_default"
    # server_default is a DefaultClause wrapping the literal
    text = str(sd.arg) if hasattr(sd, "arg") else str(sd)
    assert (
        expected_default in text
    ), f"{table}.{col} default should contain {expected_default!r}, got {text!r}"


def test_parcel_owner_share_default_is_100():
    t = Base.metadata.tables["parcel_owners"]
    sd = t.c["share_percentage"].server_default
    assert sd is not None
    text = str(sd.arg) if hasattr(sd, "arg") else str(sd)
    assert "100" in text


def test_alert_acknowledged_defaults_false():
    t = Base.metadata.tables["alerts"]
    sd = t.c["acknowledged"].server_default
    assert sd is not None
    text = str(sd.arg) if hasattr(sd, "arg") else str(sd)
    assert "false" in text.lower()
