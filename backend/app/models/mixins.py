"""Reusable mixins for ORM models.

``TimestampMixin`` adds ``created_at`` / ``updated_at`` columns with proper
timezone-aware defaults. These are DB-managed via ``server_default`` so they
work even when rows are inserted outside SQLAlchemy (raw SQL, psql, etc.).
"""

from __future__ import annotations

from sqlalchemy import (
    Column as SaColumn,  # renamed to avoid confusion with Column from sqlalchemy
)
from sqlalchemy import DateTime, func


class TimestampMixin:
    """Adds ``created_at`` and ``updated_at`` timezone-aware timestamps."""

    created_at = SaColumn(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at = SaColumn(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
