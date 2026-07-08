"""
JARVIX — Alembic Migration Environment
Auto-detects PostgreSQL (AWS) vs SQLite (local) from settings.effective_database_url
"""

import asyncio
import sys
from logging.config import fileConfig
from pathlib import Path

from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import create_async_engine

from alembic import context

# Make project root importable
sys.path.insert(0, str(Path(__file__).parent.parent))

from backend.core.config import settings
from backend.core.database import Base
# Import all models so they're registered on Base.metadata
from backend.core.database import (  # noqa: F401
    Conversation, Message, Memory, Document, Agent, Task, UserPreferences,
)

config = context.config

# Override the sqlalchemy.url from alembic.ini with our runtime setting
config.set_main_option("sqlalchemy.url", settings.effective_database_url)

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """Run migrations without a live DB connection (generates SQL only)."""
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=target_metadata)
    with context.begin_transaction():
        context.run_migrations()


async def run_migrations_online() -> None:
    """Run migrations against the live DB (PostgreSQL or SQLite)."""
    connectable = create_async_engine(
        settings.effective_database_url,
        poolclass=pool.NullPool,
    )

    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)

    await connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    asyncio.run(run_migrations_online())
