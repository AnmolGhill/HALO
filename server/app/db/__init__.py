"""Centralized async database package for HALO (Neon PostgreSQL + asyncpg exclusively).

Importing from ``app.db`` exposes the single source of truth for database access:
- ``Base``: SQLAlchemy DeclarativeBase inherited by all ORM models.
- ``engine``: Pooled asynchronous SQLAlchemy engine powered by ``asyncpg``.
- ``AsyncSessionLocal``: ``async_sessionmaker`` creating one ``AsyncSession`` per request.
- ``get_db``: FastAPI async dependency yielding a managed ``AsyncSession``.
- ``check_database_health``: Lightweight async ``SELECT 1`` readiness check.
"""

from app.db.base import Base
from app.db.session import AsyncSessionLocal, check_database_health, engine, get_db

__all__ = [
    "Base",
    "engine",
    "AsyncSessionLocal",
    "get_db",
    "check_database_health",
]
