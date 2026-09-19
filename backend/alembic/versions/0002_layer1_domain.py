"""Layer 1 domain model.

Adds 13 new tables (Project, Owner, ParcelOwner, Mutation, Encumbrance,
LitigationCase, Award, Payment, RiskAssessment, Alert, Document,
OfficerAction, AuditLog) and extends the existing ``parcels`` table with:

* a ``project_id`` foreign key to ``projects.id`` (ON DELETE SET NULL)
* proper timezone-aware timestamps (``created_at`` / ``updated_at`` are
  upgraded from ``DATE`` to ``TIMESTAMP WITH TIME ZONE`` with server defaults)

Revision ID: 0002
Revises: 0001
Create Date: 2024-02-01 00:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # ------------------------------------------------------------------
    # 1. Create projects table FIRST so the parcels.project_id FK below
    #    can resolve. (Original Layer 1 ordering created projects AFTER
    #    the parcels FK; that worked in mock tests but fails against
    #    real PostgreSQL because the FK target table must exist.)
    # ------------------------------------------------------------------
    op.create_table(
        "projects",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("code", sa.String(50), nullable=False, unique=True, index=True),
        sa.Column("name", sa.String(200), nullable=False, index=True),
        sa.Column("description", sa.Text()),
        sa.Column(
            "status",
            sa.String(50),
            server_default="planning",
            nullable=False,
            index=True,
        ),
        sa.Column("budget_allocation", sa.Numeric(15, 2)),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )

    # ------------------------------------------------------------------
    # 2. Extend parcels table: add project_id column + FK + upgrade
    #    created_at / updated_at from DATE to TIMESTAMPTZ.
    # ------------------------------------------------------------------
    # Add project_id FK column (nullable for backward compatibility).
    op.add_column(
        "parcels",
        sa.Column(
            "project_id",
            sa.Integer(),
            nullable=True,
        ),
    )
    op.create_index("ix_parcels_project_id", "parcels", ["project_id"])
    op.create_foreign_key(
        "fk_parcels_project_id_projects",
        "parcels",
        "projects",
        ["project_id"],
        ["id"],
        ondelete="SET NULL",
    )

    # Upgrade created_at / updated_at from DATE to TIMESTAMPTZ.
    # Existing DATE values are cast to midnight UTC; existing NULLs stay NULL.
    op.alter_column(
        "parcels",
        "created_at",
        existing_type=sa.Date(),
        type_=sa.DateTime(timezone=True),
        postgresql_using="created_at::timestamptz",
        server_default=sa.text("now()"),
        existing_nullable=True,
    )
    op.alter_column(
        "parcels",
        "updated_at",
        existing_type=sa.Date(),
        type_=sa.DateTime(timezone=True),
        postgresql_using="updated_at::timestamptz",
        server_default=sa.text("now()"),
        existing_nullable=True,
    )

    # ------------------------------------------------------------------
    # 3. owners
    # ------------------------------------------------------------------
    op.create_table(
        "owners",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("name", sa.String(200), nullable=False, index=True),
        sa.Column("aadhaar_number", sa.String(20), unique=True, index=True),
        sa.Column("pan_number", sa.String(20), unique=True, index=True),
        sa.Column("phone", sa.String(20)),
        sa.Column("email", sa.String(200)),
        sa.Column("address", sa.Text()),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )

    # ------------------------------------------------------------------
    # 4. parcel_owners (junction)
    # ------------------------------------------------------------------
    op.create_table(
        "parcel_owners",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "parcel_id",
            sa.Integer(),
            sa.ForeignKey("parcels.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column(
            "owner_id",
            sa.Integer(),
            sa.ForeignKey("owners.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column(
            "share_percentage",
            sa.Numeric(5, 2),
            server_default="100.00",
            nullable=False,
        ),
        sa.Column(
            "role",
            sa.String(50),
            server_default="primary",
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.UniqueConstraint(
            "parcel_id",
            "owner_id",
            name="uq_parcel_owner",
        ),
        sa.CheckConstraint(
            "share_percentage >= 0 AND share_percentage <= 100",
            name="ck_parcel_owner_share_range",
        ),
    )

    # ------------------------------------------------------------------
    # 5. mutations
    # ------------------------------------------------------------------
    op.create_table(
        "mutations",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "parcel_id",
            sa.Integer(),
            sa.ForeignKey("parcels.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column("mutation_date", sa.Date(), nullable=False, index=True),
        sa.Column("mutation_type", sa.String(50), nullable=False, index=True),
        sa.Column("from_owner", sa.String(200)),
        sa.Column("to_owner", sa.String(200)),
        sa.Column("document_ref", sa.String(200)),
        sa.Column("notes", sa.Text()),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )

    # ------------------------------------------------------------------
    # 6. encumbrances
    # ------------------------------------------------------------------
    op.create_table(
        "encumbrances",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "parcel_id",
            sa.Integer(),
            sa.ForeignKey("parcels.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column(
            "encumbrance_type",
            sa.String(50),
            nullable=False,
            index=True,
        ),
        sa.Column("description", sa.Text()),
        sa.Column("amount", sa.Numeric(12, 2)),
        sa.Column(
            "status",
            sa.String(50),
            server_default="active",
            nullable=False,
            index=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )

    # ------------------------------------------------------------------
    # 7. litigation_cases
    # ------------------------------------------------------------------
    op.create_table(
        "litigation_cases",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "parcel_id",
            sa.Integer(),
            sa.ForeignKey("parcels.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column("case_number", sa.String(100), nullable=False, index=True),
        sa.Column("court_name", sa.String(200)),
        sa.Column("filed_date", sa.Date(), index=True),
        sa.Column(
            "status",
            sa.String(50),
            server_default="pending",
            nullable=False,
            index=True,
        ),
        sa.Column("summary", sa.Text()),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )

    # ------------------------------------------------------------------
    # 8. awards
    # ------------------------------------------------------------------
    op.create_table(
        "awards",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "parcel_id",
            sa.Integer(),
            sa.ForeignKey("parcels.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column(
            "award_number",
            sa.String(100),
            nullable=False,
            unique=True,
            index=True,
        ),
        sa.Column("award_date", sa.Date(), nullable=False, index=True),
        sa.Column("award_amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("authority", sa.String(200)),
        sa.Column(
            "status",
            sa.String(50),
            server_default="issued",
            nullable=False,
            index=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )

    # ------------------------------------------------------------------
    # 9. payments
    # ------------------------------------------------------------------
    op.create_table(
        "payments",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "award_id",
            sa.Integer(),
            sa.ForeignKey("awards.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column(
            "payment_ref",
            sa.String(100),
            nullable=False,
            unique=True,
            index=True,
        ),
        sa.Column("payment_date", sa.Date(), nullable=False, index=True),
        sa.Column("amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("payment_mode", sa.String(50)),
        sa.Column(
            "status",
            sa.String(50),
            server_default="completed",
            nullable=False,
            index=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )

    # ------------------------------------------------------------------
    # 10. risk_assessments
    # ------------------------------------------------------------------
    op.create_table(
        "risk_assessments",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "parcel_id",
            sa.Integer(),
            sa.ForeignKey("parcels.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column("risk_score", sa.Integer(), nullable=False),
        sa.Column("risk_level", sa.String(20), index=True),
        sa.Column("explanation", sa.Text()),
        sa.Column(
            "assessed_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
            index=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "risk_score >= 0 AND risk_score <= 100",
            name="ck_risk_score_range",
        ),
    )

    # ------------------------------------------------------------------
    # 11. alerts
    # ------------------------------------------------------------------
    op.create_table(
        "alerts",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "parcel_id",
            sa.Integer(),
            sa.ForeignKey("parcels.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column(
            "alert_type",
            sa.String(50),
            nullable=False,
            index=True,
        ),
        sa.Column(
            "severity",
            sa.String(20),
            server_default="medium",
            nullable=False,
            index=True,
        ),
        sa.Column("description", sa.Text()),
        sa.Column(
            "triggered_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
            index=True,
        ),
        sa.Column(
            "acknowledged",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )

    # ------------------------------------------------------------------
    # 12. documents
    # ------------------------------------------------------------------
    op.create_table(
        "documents",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "parcel_id",
            sa.Integer(),
            sa.ForeignKey("parcels.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column(
            "document_type",
            sa.String(50),
            nullable=False,
            index=True,
        ),
        sa.Column("file_ref", sa.String(500), nullable=False),
        sa.Column("file_size", sa.Integer()),
        sa.Column("mime_type", sa.String(100)),
        sa.Column(
            "uploaded_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
            index=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )

    # ------------------------------------------------------------------
    # 13. officer_actions
    # ------------------------------------------------------------------
    op.create_table(
        "officer_actions",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "parcel_id",
            sa.Integer(),
            sa.ForeignKey("parcels.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column("officer_name", sa.String(200), nullable=False, index=True),
        sa.Column("officer_designation", sa.String(200)),
        sa.Column(
            "action_type",
            sa.String(50),
            nullable=False,
            index=True,
        ),
        sa.Column("action_details", sa.Text()),
        sa.Column(
            "action_date",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
            index=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )

    # ------------------------------------------------------------------
    # 14. audit_logs (generic; no FK by design)
    # ------------------------------------------------------------------
    op.create_table(
        "audit_logs",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("entity_type", sa.String(50), nullable=False, index=True),
        sa.Column("entity_id", sa.Integer(), nullable=False, index=True),
        sa.Column("action", sa.String(50), nullable=False, index=True),
        sa.Column("changes", sa.Text()),
        sa.Column("actor", sa.String(200), index=True),
        sa.Column("ip_address", sa.String(45)),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
            index=True,
        ),
    )


def downgrade() -> None:
    # Drop in reverse dependency order to satisfy FK constraints.
    op.drop_table("audit_logs")
    op.drop_table("officer_actions")
    op.drop_table("documents")
    op.drop_table("alerts")
    op.drop_table("risk_assessments")
    op.drop_table("payments")
    op.drop_table("awards")
    op.drop_table("litigation_cases")
    op.drop_table("encumbrances")
    op.drop_table("mutations")
    op.drop_table("parcel_owners")
    op.drop_table("owners")
    op.drop_table("projects")

    # Revert parcels.created_at / updated_at to DATE.
    op.alter_column(
        "parcels",
        "created_at",
        existing_type=sa.DateTime(timezone=True),
        type_=sa.Date(),
        postgresql_using="created_at::date",
        server_default=None,
        existing_nullable=True,
    )
    op.alter_column(
        "parcels",
        "updated_at",
        existing_type=sa.DateTime(timezone=True),
        type_=sa.Date(),
        postgresql_using="updated_at::date",
        server_default=None,
        existing_nullable=True,
    )

    # Drop the project_id column and its index/constraint.
    op.drop_constraint(
        "fk_parcels_project_id_projects",
        "parcels",
        type_="foreignkey",
    )
    op.drop_index("ix_parcels_project_id", table_name="parcels")
    op.drop_column("parcels", "project_id")
