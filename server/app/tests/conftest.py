"""Pytest configuration for the HALO async Neon PostgreSQL (asyncpg) server.

Database policy:
- SQLite and psycopg/psycopg2 are completely removed.
- ``test_core_unit.py`` runs fully offline with zero database needed.
- ``test_postgres_integration.py`` runs against live PostgreSQL ONLY when
  ``TEST_DATABASE_URL`` is explicitly provided (never wipes primary Neon DB).
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

os.environ.setdefault("ENVIRONMENT", "test")
os.environ.setdefault(
    "DATABASE_URL",
    "postgresql+asyncpg://test_user:test_pass@localhost:5432/halo_test",
)
os.environ.setdefault("JWT_SECRET_KEY", "test-secret-key-that-is-well-over-32-characters-long")
os.environ.setdefault("EXPOSE_DEV_TOKENS", "true")
os.environ.setdefault("COOKIE_SECURE", "false")
os.environ.setdefault("AUTH_RATE_LIMIT", "1000/minute")
os.environ.setdefault("AI_RATE_LIMIT", "1000/minute")
os.environ.setdefault("DEFAULT_RATE_LIMIT", "10000/minute")
os.environ.setdefault("CORS_ORIGINS", "http://localhost:5173")

_TMP_UPLOADS = tempfile.TemporaryDirectory()
os.environ.setdefault("UPLOAD_DIR", str(Path(_TMP_UPLOADS.name) / "uploads"))
