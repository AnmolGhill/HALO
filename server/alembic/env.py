"""Async Alembic migration environment configured exclusively for Neon PostgreSQL (asyncpg).

How async Alembic works in HALO (for beginners):
1. ``import app.models`` registers every ORM model on ``Base.metadata``.
2. ``env.py`` reads the normalized ``postgresql+asyncpg://`` URL from
   ``app.core.config.settings`` (preferring ``DIRECT_DATABASE_URL`` when set).
3. ``run_async_migrations()`` creates a temporary ``AsyncEngine`` using
   ``NullPool`` + Neon TLS settings, then calls ``connection.run_sync(...)``
   because Alembic's schema diff/execution API runs inside SQLAlchemy's sync bridge.
4. PostgreSQL executes each migration transactionally, so errors roll back cleanly.
"""

from __future__ import annotations

import asyncio
from logging.config import fileConfig

from alembic import context
from sqlalchemy.engine import Connection

import app.models  # noqa: F401  -- Register all ORM tables on Base.metadata
from app.core.config import settings
from app.db.base import Base
from app.db.session import build_async_postgresql_engine

config = context.config

# Escape "%" for ConfigParser interpolation (URL-encoded password characters).
db_url = settings.alembic_database_url
config.set_main_option("sqlalchemy.url", db_url.replace("%", "%%"))

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """Generate SQL migration scripts offline without connecting to Neon."""
    context.configure(
        url=db_url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
        compare_server_default=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    """Execute Alembic migration commands inside a synchronous connection bridge."""
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        compare_type=True,
        compare_server_default=True,
        transaction_per_migration=True,
    )
    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    """Open an asyncpg connection to Neon PostgreSQL (no pool) and run migrations."""
    connectable = build_async_postgresql_engine(
        db_url,
        use_null_pool=True,
        command_timeout=120.0,
    )
    try:
        async with connectable.connect() as connection:
            await connection.run_sync(do_run_migrations)
    finally:
        await connectable.dispose()


def run_migrations_online() -> None:
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
