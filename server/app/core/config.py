"""Application configuration loaded from environment variables using Pydantic Settings v2.

Important architectural rules:
- HALO uses **Neon PostgreSQL exclusively** via the asynchronous ``asyncpg`` driver.
- There is NO SQLite support, NO ``psycopg``/``psycopg2`` dependency, and NO fallback
  to any local database file.
- All secrets (``DATABASE_URL``, ``JWT_SECRET_KEY``, ``GEMINI_API_KEY``) must come
  from environment variables or ``server/.env`` and are never hardcoded.
"""

from __future__ import annotations

import secrets
from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed application settings validated automatically at startup."""

    # Load variables from `server/.env` regardless of which directory uvicorn is launched from.
    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[2] / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # --- Application metadata & server binding ---
    app_name: str = "HALO Healthcare API"
    app_version: str = "2.0.0"
    environment: Literal["development", "staging", "production", "test"] = "development"
    host: str = Field(
        default="0.0.0.0",
        description="Network interface uvicorn binds to when running `python -m app.main`.",
    )
    port: int = Field(
        default=8000,
        ge=1,
        le=65535,
        description="TCP port uvicorn listens on (read automatically from `PORT` in server/.env).",
    )
    debug: bool = False
    log_level: str = "INFO"
    api_v1_prefix: str = "/api/v1"

    # --- Neon PostgreSQL Database (REQUIRED — asyncpg only) ---
    database_url: str = Field(
        ...,
        description="Neon PostgreSQL async URL (postgresql+asyncpg://USER:PASS@HOST/DB).",
    )
    direct_database_url: str | None = Field(
        default=None,
        description="Optional direct (non-pooled) Neon async URL preferred by Alembic migrations.",
    )
    db_ssl_require: bool = Field(
        default=True,
        description="Require TLS/SSL when connecting to Neon PostgreSQL via asyncpg.",
    )
    db_pool_size: int = Field(default=5, ge=1, le=50)
    db_max_overflow: int = Field(default=10, ge=0, le=50)
    db_pool_timeout: int = Field(default=30, ge=5, le=120)
    db_pool_recycle: int = Field(default=1800, ge=60, le=7200)
    db_echo: bool = False

    # --- JWT Authentication ---
    jwt_secret_key: str = Field(
        default_factory=lambda: secrets.token_urlsafe(48),
        description="Secret key used to sign JWT tokens. Must be set explicitly in production.",
    )
    jwt_algorithm: Literal["HS256", "HS384", "HS512"] = "HS256"
    jwt_issuer: str = "halo-api"
    jwt_audience: str = "halo-client"
    access_token_expire_minutes: int = Field(default=15, ge=1, le=120)
    refresh_token_expire_days: int = Field(default=7, ge=1, le=90)
    password_reset_expire_minutes: int = Field(default=30, ge=5, le=120)
    email_verify_expire_hours: int = Field(default=24, ge=1, le=168)
    otp_expire_minutes: int = Field(default=10, ge=1, le=60)

    # --- Cookies & CSRF Protection ---
    cookie_secure: bool = False
    cookie_samesite: Literal["lax", "strict", "none"] = "lax"
    cookie_domain: str | None = None
    refresh_cookie_name: str = "halo_refresh_token"
    csrf_cookie_name: str = "halo_csrf_token"
    csrf_header_name: str = "X-CSRF-Token"

    # --- CORS ---
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # --- Redis & Rate Limiting ---
    redis_url: str | None = None
    auth_rate_limit: str = "20/15minutes"
    ai_rate_limit: str = "10/minute"
    default_rate_limit: str = "120/minute"

    # --- Google Gemini AI (Server-side only) ---
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    gemini_timeout_seconds: float = Field(default=30.0, ge=5.0, le=120.0)
    debug_prompts: bool = False

    # --- File Uploads ---
    upload_dir: str = "./uploads"
    max_upload_size_mb: int = Field(default=10, ge=1, le=50)
    max_profile_image_mb: int = Field(default=5, ge=1, le=20)

    # --- Frontend & Optional Email Delivery ---
    frontend_url: str = "http://localhost:5173"
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_user: str | None = None
    smtp_password: str | None = None
    smtp_from_email: str = "noreply@halo.local"
    expose_dev_tokens: bool = False

    @staticmethod
    def _normalize_async_postgres_url(raw: str) -> str:
        """Normalize a PostgreSQL / Neon URL for SQLAlchemy's ``asyncpg`` dialect.

        - Converts standard ``postgres://`` and ``postgresql://`` URLs copied from
          the Neon Console to ``postgresql+asyncpg://``.
        - Strips libpq-only query flags (``sslmode``, ``channel_binding``) that
          ``asyncpg.connect()`` rejects, while TLS is configured cleanly via
          ``connect_args={"ssl": ssl_context}`` in ``app/db/session.py``.
        - Rejects non-PostgreSQL URLs (including SQLite) and ``psycopg`` drivers.
        """
        cleaned = raw.strip()
        if cleaned.startswith("postgres://"):
            cleaned = "postgresql+asyncpg://" + cleaned[len("postgres://") :]
        elif cleaned.startswith("postgresql://"):
            cleaned = "postgresql+asyncpg://" + cleaned[len("postgresql://") :]

        if not cleaned.startswith("postgresql+asyncpg://"):
            raise ValueError(
                "DATABASE_URL must use PostgreSQL with the asyncpg driver "
                "(example: postgresql+asyncpg://USER:PASSWORD@HOST/DATABASE)."
            )

        parts = urlsplit(cleaned)
        query_items = dict(parse_qsl(parts.query, keep_blank_values=True))
        # asyncpg does not accept libpq parameters `sslmode` or `channel_binding`.
        query_items.pop("channel_binding", None)
        sslmode = query_items.pop("sslmode", None)
        if sslmode == "disable":
            query_items["ssl"] = "disable"
        return urlunsplit(
            (parts.scheme, parts.netloc, parts.path, urlencode(query_items), parts.fragment)
        )

    @field_validator("database_url", mode="before")
    @classmethod
    def validate_database_url(cls, value: str) -> str:
        if not isinstance(value, str) or not value.strip():
            raise ValueError(
                "DATABASE_URL is required. Configure your Neon PostgreSQL asyncpg URL in server/.env."
            )
        return cls._normalize_async_postgres_url(value)

    @field_validator("direct_database_url", mode="before")
    @classmethod
    def validate_direct_database_url(cls, value: str | None) -> str | None:
        if value is None or (isinstance(value, str) and not value.strip()):
            return None
        return cls._normalize_async_postgres_url(value)

    @field_validator(
        "cookie_domain",
        "redis_url",
        "smtp_host",
        "smtp_user",
        "smtp_password",
        mode="before",
    )
    @classmethod
    def empty_str_to_none(cls, value: str | None) -> str | None:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @model_validator(mode="after")
    def validate_production_secrets(self) -> Settings:
        """Fail fast at startup if insecure settings are left enabled in production."""
        if self.environment == "production":
            if (
                not self.jwt_secret_key
                or self.jwt_secret_key.startswith("CHANGE_ME")
                or len(self.jwt_secret_key) < 32
            ):
                raise ValueError(
                    "JWT_SECRET_KEY must be set to a strong secret (>= 32 chars) in production."
                )
            self.debug_prompts = False
            self.expose_dev_tokens = False
            if not self.cookie_secure:
                raise ValueError("COOKIE_SECURE must be true in production (HTTPS).")
            if "*" in self.cors_origin_list:
                raise ValueError("CORS_ORIGINS must not contain '*' in production.")
        return self

    @staticmethod
    def is_neon_pooled_url(url: str) -> bool:
        """Return True when a URL targets Neon's PgBouncer connection pooler (``-pooler``)."""
        return "-pooler." in url.lower()

    @property
    def alembic_database_url(self) -> str:
        """Prefer the direct (non-pooled) Neon URL for DDL migrations.

        If ``DIRECT_DATABASE_URL`` is not explicitly configured and ``DATABASE_URL``
        points to a Neon ``-pooler.`` endpoint, automatically derive the matching
        direct endpoint so Alembic DDL runs without PgBouncer pooling stalls.
        """
        if self.direct_database_url:
            return self.direct_database_url
        if self.is_neon_pooled_url(self.database_url):
            return self.database_url.replace("-pooler.", ".", 1)
        return self.database_url

    @property
    def cors_origin_list(self) -> list[str]:
        return [item.strip().rstrip("/") for item in self.cors_origins.split(",") if item.strip()]

    @property
    def gemini_configured(self) -> bool:
        return bool(self.gemini_api_key and self.gemini_api_key.strip())

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_size_mb * 1024 * 1024

    @property
    def max_profile_image_bytes(self) -> int:
        return self.max_profile_image_mb * 1024 * 1024

    @property
    def upload_path(self) -> Path:
        path = Path(self.upload_dir)
        path.mkdir(parents=True, exist_ok=True)
        return path


@lru_cache
def get_settings() -> Settings:
    """Return cached Settings singleton so `.env` is parsed once."""
    return Settings()


settings = get_settings()
