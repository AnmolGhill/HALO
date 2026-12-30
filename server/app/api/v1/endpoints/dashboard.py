"""Async dashboard summary endpoint aggregating user health profile and counts."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies.auth import get_current_user
from app.dependencies.database import get_db
from app.models.conversation import AIConversation
from app.models.medical_report import HealthPrediction, MedicalImageRecord, MedicalReport
from app.models.medicine import MedicineCheckRecord
from app.models.user import User
from app.services.user_service import UserService

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


@router.get("/summary")
async def get_dashboard_summary(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    profile = await UserService(db).get_complete_profile(current_user.id)
    reports_count = await db.scalar(
        select(func.count(MedicalReport.id)).where(MedicalReport.user_id == current_user.id)
    )
    predictions_count = await db.scalar(
        select(func.count(HealthPrediction.id)).where(HealthPrediction.user_id == current_user.id)
    )
    medicine_checks_count = await db.scalar(
        select(func.count(MedicineCheckRecord.id)).where(MedicineCheckRecord.user_id == current_user.id)
    )
    images_count = await db.scalar(
        select(func.count(MedicalImageRecord.id)).where(MedicalImageRecord.user_id == current_user.id)
    )
    conversations_count = await db.scalar(
        select(func.count(AIConversation.id)).where(AIConversation.user_id == current_user.id)
    )

    return {
        "success": True,
        "data": {
            "user": profile["profile"],
            "health": profile["health"],
            "recent_activities": profile["activities"][:10],
            "metrics": {
                "medical_reports": reports_count or 0,
                "health_predictions": predictions_count or 0,
                "medicine_checks": medicine_checks_count or 0,
                "medical_images": images_count or 0,
                "ai_conversations": conversations_count or 0,
            },
        },
    }
