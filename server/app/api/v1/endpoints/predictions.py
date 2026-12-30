"""Health risk prediction endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies.auth import get_current_user
from app.dependencies.database import get_db
from app.models.user import User
from app.repositories.report_repository import ReportRepository
from app.schemas.prediction import HealthRiskPredictionRequest, HealthRiskPredictionResponse
from app.services.prediction_service import PredictionService

router = APIRouter(prefix="/predictions", tags=["Health Risk Predictions"])


def _to_response(record) -> HealthRiskPredictionResponse:
    return HealthRiskPredictionResponse(
        id=record.id,
        risk_score=record.risk_score,
        risk_category=record.risk_category,
        bmi=float(record.input_metrics.get("bmi", 0.0)),
        risk_factors=record.risk_factors,
        explanation=record.explanation,
        recommendations=record.recommendations,
        disclaimer=record.disclaimer,
        created_at=record.created_at,
    )


@router.post("/health-risk", response_model=HealthRiskPredictionResponse, status_code=201)
async def predict_health_risk(
    payload: HealthRiskPredictionRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> HealthRiskPredictionResponse:
    record = await PredictionService(db).create_prediction(
        user_id=current_user.id,
        payload=payload,
    )
    return _to_response(record)


@router.get("/health-risk/history", response_model=list[HealthRiskPredictionResponse])
async def list_health_risk_history(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[HealthRiskPredictionResponse]:
    records = await ReportRepository(db).list_predictions_for_user(current_user.id)
    return [_to_response(r) for r in records]
