"""Async-aware Alembic environment.

Reads configuration from ``app.core.config.settings`` so there is exactly one
source of truth for the database URL. Uses ``async_engine_from_config`` to
support the ``postgresql+asyncpg`` driver used at runtime.
"""

from __future__ import annotations

import asyncio
from logging.config import fileConfig

from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import async_engine_from_config

from alembic import context
from app.core.config import settings

# Import Base and all models so target_metadata captures every table.
from app.models import Base

# Alembic Config object – provides access to values in alembic.ini.
config = context.config

# Inject runtime DB URL into Alembic config so migrations use the same
# connection string as the application.
config.set_main_option("sqlalchemy.url", str(settings.SQLALCHEMY_DATABASE_URI))

# Configure Python logging if alembic.ini defines it.
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Single metadata object for autogenerate to diff against.
target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """Render migrations as SQL without a live DB connection."""
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


async def run_migrations_online() -> None:
    """Run migrations against a live DB using an async engine."""
    connectable = async_engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)

    await connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    asyncio.run(run_migrations_online())
