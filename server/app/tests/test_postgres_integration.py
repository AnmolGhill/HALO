"""Optional live async Neon PostgreSQL (asyncpg) integration test.

Runs strictly against ``TEST_DATABASE_URL`` so primary Neon data is never modified.
"""

from __future__ import annotations

import os

import pytest
from sqlalchemy import text

from app.db.session import build_async_postgresql_engine

TEST_PG_URL = os.getenv("TEST_DATABASE_URL", "").strip()

pytestmark = pytest.mark.skipif(
    not TEST_PG_URL,
    reason="Set TEST_DATABASE_URL to a dedicated asyncpg PostgreSQL test database to run live tests.",
)


@pytest.mark.asyncio
async def test_async_postgres_connectivity() -> None:
    engine = build_async_postgresql_engine(TEST_PG_URL, use_null_pool=True)
    try:
        async with engine.connect() as conn:
            result = (await conn.execute(text("SELECT 1"))).scalar_one()
            assert result == 1
    finally:
        await engine.dispose()
