"""Central API v1 router aggregator."""

from __future__ import annotations

from fastapi import APIRouter

from app.api.v1.endpoints import (
    ai_assistant,
    auth,
    dashboard,
    medical_images,
    medicines,
    predictions,
    reports,
    users,
)
from app.core.config import settings
from app.db.session import check_database_health

api_v1_router = APIRouter()


@api_v1_router.get("/health", tags=["Health"])
async def health_check_v1() -> dict:
    """Return service status and live async Neon PostgreSQL connectivity."""
    db_ok = await check_database_health()
    return {
        "success": db_ok,
        "status": "healthy" if db_ok else "degraded",
        "service": settings.app_name,
        "version": settings.app_version,
        "database": "postgresql+asyncpg",
        "diagnosisConfigured": settings.gemini_configured,
        "data": {
            "service": settings.app_name,
            "status": "healthy" if db_ok else "degraded",
            "version": settings.app_version,
            "database": "postgresql+asyncpg",
            "diagnosisConfigured": settings.gemini_configured,
        },
    }


api_v1_router.include_router(auth.router)
api_v1_router.include_router(users.router)
api_v1_router.include_router(dashboard.router)
api_v1_router.include_router(reports.router)
api_v1_router.include_router(medicines.router)
api_v1_router.include_router(predictions.router)
api_v1_router.include_router(medical_images.router)
api_v1_router.include_router(ai_assistant.router)
