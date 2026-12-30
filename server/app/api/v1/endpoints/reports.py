"""Async medical report upload, AI analysis, retrieval, and deletion endpoints."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, File, Request, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import NotFoundError
from app.dependencies.auth import ensure_patient_access, get_current_user
from app.dependencies.database import get_db
from app.middleware.security import limiter
from app.models.user import User
from app.repositories.report_repository import ReportRepository
from app.repositories.user_repository import UserRepository
from app.schemas.report import MedicalReportResponse
from app.services.report_service import ReportService
from app.utils.file_handler import delete_upload_file

router = APIRouter(prefix="/reports", tags=["Medical Reports"])


@router.post("/analyze", response_model=MedicalReportResponse, status_code=201)
@limiter.limit(settings.ai_rate_limit)
async def upload_and_analyze_report(
    request: Request,
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MedicalReportResponse:
    report = await ReportService(db).upload_and_analyze_report(
        user_id=current_user.id,
        upload=file,
    )
    return MedicalReportResponse.model_validate(report)


@router.get("", response_model=list[MedicalReportResponse])
async def list_my_reports(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[MedicalReportResponse]:
    reports = await ReportRepository(db).list_reports_for_user(current_user.id)
    return [MedicalReportResponse.model_validate(r) for r in reports]


@router.get("/{report_id}", response_model=MedicalReportResponse)
async def get_report(
    report_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MedicalReportResponse:
    report = await ReportRepository(db).get_report_by_id(report_id)
    if report is None:
        raise NotFoundError("Medical report not found.")
    await ensure_patient_access(actor=current_user, target_patient_id=report.user_id, db=db, write=False)
    await UserRepository(db).write_audit_log(
        action="medical_report.read",
        actor_user_id=current_user.id,
        target_user_id=report.user_id,
        resource_type="medical_report",
        resource_id=str(report.id),
    )
    await db.commit()
    return MedicalReportResponse.model_validate(report)


@router.delete("/{report_id}")
async def delete_report(
    report_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    report = await ReportRepository(db).get_report_by_id(report_id)
    if report is None:
        raise NotFoundError("Medical report not found.")
    await ensure_patient_access(actor=current_user, target_patient_id=report.user_id, db=db, write=True)
    stored_path = report.stored_filename
    await db.delete(report)
    await db.commit()
    delete_upload_file(stored_path)
    return {"success": True, "message": "Medical report deleted."}
