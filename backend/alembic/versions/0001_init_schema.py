"""Initial schema: parcels table with PostGIS geometry.

Revision ID: 0001
Revises:
Create Date: 2024-01-01 00:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from geoalchemy2 import Geometry

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Enable PostGIS extension (idempotent).
    op.execute("CREATE EXTENSION IF NOT EXISTS postgis")

    op.create_table(
        "parcels",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("parcel_id", sa.String(50), nullable=False, unique=True, index=True),
        sa.Column("owner_name", sa.String(200)),
        sa.Column("area_ha", sa.Numeric(10, 3)),
        sa.Column("geometry", Geometry("POLYGON", srid=4326)),
        sa.Column("mutation_chain", sa.Text()),
        sa.Column("encumbrance", sa.String(200)),
        sa.Column("litigation", sa.String(200)),
        sa.Column("award_amount", sa.Numeric(12, 2)),
        sa.Column("paid_amount", sa.Numeric(12, 2)),
        sa.Column(
            "satellite_change_alert",
            sa.Boolean(),
            server_default=sa.text("false"),
        ),
        sa.Column("risk_score", sa.Integer()),
        sa.Column("ai_explanation", sa.Text()),
        sa.Column("statutory_recommendation", sa.Text()),
        sa.Column("officer_action", sa.String(200)),
        sa.Column("created_at", sa.Date()),
        sa.Column("updated_at", sa.Date()),
    )


def downgrade() -> None:
    op.drop_table("parcels")
    # Intentionally do NOT drop the postgis extension; other consumers may depend on it.
