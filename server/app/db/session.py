"""Async Neon PostgreSQL engine, session factory, and health check (SQLAlchemy 2.x + asyncpg).

Key design points (for beginners):
- ``create_async_engine()`` maintains a reusable pool of non-blocking ``asyncpg``
  connections to Neon PostgreSQL so FastAPI can handle many concurrent requests.
- **TLS / SSL**: ``asyncpg`` uses Python's ``ssl.SSLContext`` (via ``connect_args={"ssl": ...}``)
  rather than libpq's ``sslmode=require`` query parameter.
- **Neon PgBouncer (``-pooler``)**: Transaction-mode pooling does not allow cached
  prepared statements across clients, so ``statement_cache_size=0`` is set automatically
  whenever the URL hostname contains ``-pooler.``.
- **No SQLite / no psycopg**: Only ``postgresql+asyncpg://`` URLs are accepted.
"""

from __future__ import annotations

import ssl
from collections.abc import AsyncGenerator
from typing import Any
from urllib.parse import parse_qsl, urlsplit

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger("halo.db")


def _build_ssl_context(database_url: str) -> ssl.SSLContext | bool:
    """Return a verified TLS context for Neon unless the URL explicitly sets ``ssl=disable``."""
    params = dict(parse_qsl(urlsplit(database_url).query, keep_blank_values=True))
    if params.get("ssl") == "disable":
        return False
    if settings.db_ssl_require or params.get("ssl") in {"require", "verify-ca", "verify-full"}:
        return ssl.create_default_context()
    return False


def build_async_postgresql_engine(
    database_url: str,
    *,
    use_null_pool: bool = False,
    command_timeout: float = 30.0,
) -> AsyncEngine:
    """Create a hardened asynchronous SQLAlchemy Engine for Neon PostgreSQL (``asyncpg``).

    Args:
        database_url: Normalized ``postgresql+asyncpg://...`` URL.
        use_null_pool: When ``True`` (e.g., Alembic migrations or short scripts),
            connections close immediately instead of remaining pooled.
        command_timeout: Per-statement timeout in seconds (higher for remote DDL migrations).
    """
    if not database_url.startswith("postgresql+asyncpg://"):
        raise ValueError(
            "Invalid database URL: HALO requires Neon PostgreSQL with the asyncpg driver "
            "(postgresql+asyncpg://USER:PASSWORD@HOST/DATABASE)."
        )

    connect_args: dict[str, Any] = {
        "timeout": 30.0 if use_null_pool else 10.0,
        "command_timeout": command_timeout,
    }

    ssl_option = _build_ssl_context(database_url)
    if ssl_option is not False:
        connect_args["ssl"] = ssl_option

    # Neon pooled URLs (-pooler.) sit behind PgBouncer in transaction mode.
    # Disabling asyncpg's statement cache prevents DuplicatePreparedStatementError.
    if settings.is_neon_pooled_url(database_url):
        connect_args["statement_cache_size"] = 0

    engine_kwargs: dict[str, Any] = {
        "echo": settings.db_echo,
        "future": True,
        "pool_pre_ping": True,  # Reconnect cleanly after Neon serverless scale-to-zero wakeups.
        "connect_args": connect_args,
    }

    if use_null_pool:
        engine_kwargs["poolclass"] = NullPool
    else:
        engine_kwargs["pool_size"] = settings.db_pool_size
        engine_kwargs["max_overflow"] = settings.db_max_overflow
        engine_kwargs["pool_timeout"] = settings.db_pool_timeout
        engine_kwargs["pool_recycle"] = settings.db_pool_recycle

    return create_async_engine(database_url, **engine_kwargs)


# Single shared async engine reused across the entire FastAPI application.
engine: AsyncEngine = build_async_postgresql_engine(settings.database_url)

# Factory creating a fresh AsyncSession per HTTP request.
# expire_on_commit=False allows reading attributes safely after `await db.commit()`.
AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI async dependency providing an isolated PostgreSQL session per request.

    Lifecycle:
    1. Opens an ``AsyncSession`` borrowed from the asyncpg connection pool.
    2. Yields it to the endpoint / service / repository chain.
    3. Rolls back automatically if an unhandled exception occurs.
    4. Closes the session cleanly inside ``async with`` to return the connection.
    """
    async with AsyncSessionLocal() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise


async def check_database_health() -> bool:
    """Verify Neon PostgreSQL connectivity asynchronously using ``SELECT 1``.

    Returns ``True`` when reachable, or ``False`` without exposing secrets/tracebacks.
    """
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        return True
    except (OSError, SQLAlchemyError) as exc:
        logger.warning(
            "Async PostgreSQL health check failed",
            extra={"action": "db.health_check", "error_type": type(exc).__name__},
        )
        return False
