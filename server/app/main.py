"""HALO FastAPI application entrypoint (async SQLAlchemy 2.x + asyncpg + Neon PostgreSQL).

Architecture flow for every HTTP request (for beginners):
Client (React/Vite)
  -> CORS & SecurityHeadersMiddleware (X-Request-ID & hardened headers)
  -> SlowAPI Rate Limiter
  -> API v1 Router (``app/api/v1/endpoints/``)
  -> FastAPI Async Dependencies (``get_db`` AsyncSession, ``get_current_user`` JWT check)
  -> Service Layer (``app/services/`` — business logic & Gemini AI)
  -> Repository Layer (``app/repositories/`` — async SQLAlchemy queries)
  -> Neon PostgreSQL (via ``asyncpg`` over TLS)

Schema management is handled exclusively by **Alembic** (``alembic upgrade head``).
There is NO SQLite fallback and NO local database creation.
"""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

import app.models  # noqa: F401  -- Ensures ORM models register on Base.metadata
from app.api.v1.api import api_v1_router
from app.core.config import get_settings, settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging, get_logger
from app.db.session import AsyncSessionLocal, check_database_health, engine
from app.middleware.security import SecurityHeadersMiddleware, limiter
from app.services.medicine_service import seed_medicine_interactions

configure_logging(settings.log_level)
logger = get_logger("halo.main")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Verify Neon PostgreSQL readiness, seed reference pairs, and cleanly dispose pool on exit."""
    logger.info("Starting HALO API (Neon PostgreSQL + asyncpg)", extra={"action": "startup"})
    if await check_database_health():
        async with AsyncSessionLocal() as db:
            try:
                await seed_medicine_interactions(db)
            except Exception:
                await db.rollback()
                logger.warning(
                    "Skipping interaction reference seed (run `alembic upgrade head` first).",
                    extra={"action": "startup.seed_skipped"},
                )
    else:
        logger.warning(
            "Neon PostgreSQL is unreachable at startup; check DATABASE_URL in server/.env.",
            extra={"action": "startup.db_unavailable"},
        )
    yield
    await engine.dispose()
    logger.info("HALO API stopped", extra={"action": "shutdown"})


def create_app() -> FastAPI:
    """Application factory returning the configured async FastAPI instance."""
    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description=(
            "Modernized async FastAPI backend for HALO (Healthcare AI Linked Operations), "
            "powered exclusively by Neon PostgreSQL, SQLAlchemy 2.x, and asyncpg."
        ),
        docs_url="/docs" if settings.environment != "production" else None,
        redoc_url="/redoc" if settings.environment != "production" else None,
        lifespan=lifespan,
    )

    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=[
            "Authorization",
            "Content-Type",
            "Accept",
            settings.csrf_header_name,
            "X-Request-ID",
        ],
        expose_headers=["X-Request-ID"],
    )
    app.add_middleware(SecurityHeadersMiddleware)

    register_exception_handlers(app)

    @app.get("/api/health", tags=["Health"])
    async def root_api_health() -> dict:
        db_ok = await check_database_health()
        return {
            "success": db_ok,
            "status": "healthy" if db_ok else "degraded",
            "service": settings.app_name,
            "version": settings.app_version,
            "database": "postgresql+asyncpg",
            "diagnosisConfigured": settings.gemini_configured,
        }

    @app.get("/healthz", tags=["Health"])
    async def liveness() -> dict:
        """Container liveness probe."""
        return {"status": "ok"}

    @app.get("/readyz", tags=["Health"])
    async def readiness() -> dict:
        """Container readiness probe verifying live Neon PostgreSQL access."""
        if not await check_database_health():
            raise HTTPException(status_code=503, detail="Database unavailable.")
        return {"status": "ready", "database": "postgresql+asyncpg"}

    app.include_router(api_v1_router, prefix=settings.api_v1_prefix)
    return app


app = create_app()


if __name__ == "__main__":
    import uvicorn

    settings = get_settings()
    uvicorn.run(
        "app.main:app",
        host=settings.host,
        port=settings.port,
        reload=settings.debug,
    )
