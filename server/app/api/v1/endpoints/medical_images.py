"""Async medical image classification endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.dependencies.auth import get_current_user
from app.dependencies.database import get_db
from app.middleware.security import limiter
from app.models.user import User
from app.repositories.report_repository import ReportRepository
from app.schemas.report import MedicalImageResponse
from app.services.report_service import ReportService

router = APIRouter(prefix="/medical-images", tags=["Medical Images"])


@router.post("/classify", response_model=MedicalImageResponse, status_code=201)
@limiter.limit(settings.ai_rate_limit)
async def classify_medical_image(
    request: Request,
    file: UploadFile = File(...),
    category_hint: str | None = Form(default=None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MedicalImageResponse:
    record = await ReportService(db).classify_medical_image(
        user_id=current_user.id,
        upload=file,
        category_hint=category_hint,
    )
    return MedicalImageResponse.model_validate(record)


@router.get("", response_model=list[MedicalImageResponse])
async def list_medical_images(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[MedicalImageResponse]:
    records = await ReportRepository(db).list_images_for_user(current_user.id)
    return [MedicalImageResponse.model_validate(r) for r in records]
