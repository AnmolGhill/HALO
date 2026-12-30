"""Async medicine interaction checking and packaging recognition endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, Request, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.dependencies.auth import get_current_user
from app.dependencies.database import get_db
from app.middleware.security import limiter
from app.models.user import User
from app.repositories.report_repository import ReportRepository
from app.schemas.medicine import (
    MedicineImageAnalysisResponse,
    MedicineInteractionRequest,
    MedicineInteractionResponse,
)
from app.services.gemini_service import MEDICAL_DISCLAIMER
from app.services.medicine_service import MedicineService

router = APIRouter(prefix="/medicines", tags=["Medicines"])

_UNCHECKED_NOTE = (
    "Interaction checks reflect HALO's curated clinical reference table only. "
    "Always verify all prescriptions, OTC drugs, and supplements with a licensed pharmacist or physician."
)


@router.post("/interactions", response_model=MedicineInteractionResponse, status_code=201)
async def check_medicine_interactions(
    payload: MedicineInteractionRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MedicineInteractionResponse:
    record = await MedicineService(db).check_interactions(
        user_id=current_user.id,
        payload=payload,
    )
    return MedicineInteractionResponse(
        id=record.id,
        medicines_queried=record.medicines_queried,
        interactions_found=record.interactions_found,
        overall_severity=record.overall_severity,
        explanation=record.explanation,
        unchecked_note=_UNCHECKED_NOTE,
        disclaimer=MEDICAL_DISCLAIMER,
        created_at=record.created_at,
    )


@router.get("/interactions/history", response_model=list[MedicineInteractionResponse])
async def list_interaction_history(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[MedicineInteractionResponse]:
    records = await ReportRepository(db).list_medicine_checks_for_user(current_user.id)
    return [
        MedicineInteractionResponse(
            id=r.id,
            medicines_queried=r.medicines_queried,
            interactions_found=r.interactions_found,
            overall_severity=r.overall_severity,
            explanation=r.explanation,
            unchecked_note=_UNCHECKED_NOTE,
            disclaimer=MEDICAL_DISCLAIMER,
            created_at=r.created_at,
        )
        for r in records
    ]


@router.post("/analyze-image", response_model=MedicineImageAnalysisResponse)
@limiter.limit(settings.ai_rate_limit)
async def analyze_medicine_image(
    request: Request,
    file: UploadFile = File(...),
    _current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MedicineImageAnalysisResponse:
    return await MedicineService(db).analyze_medicine_image(file)
