"""Health risk prediction schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class HealthRiskPredictionRequest(BaseModel):
    age: int = Field(..., ge=1, le=120)
    sex: Literal["male", "female", "other"] = "other"
    height_cm: float = Field(..., ge=50, le=260)
    weight_kg: float = Field(..., ge=10, le=400)
    systolic_bp: int | None = Field(default=None, ge=60, le=260)
    diastolic_bp: int | None = Field(default=None, ge=30, le=160)
    resting_heart_rate: int | None = Field(default=None, ge=30, le=220)
    fasting_glucose_mg_dl: float | None = Field(default=None, ge=30, le=600)
    smoker: bool = False
    physical_activity_minutes_per_week: int = Field(default=150, ge=0, le=2000)
    family_history_cardiovascular: bool = False
    family_history_diabetes: bool = False
    existing_conditions: list[str] = Field(default_factory=list, max_length=25)


class RiskFactorContribution(BaseModel):
    factor: str
    value: str
    impact: Literal["low", "moderate", "high"]
    points: float
    explanation: str


class HealthRiskPredictionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    risk_score: float
    risk_category: str
    bmi: float
    risk_factors: list[dict]
    explanation: str
    recommendations: list[str]
    disclaimer: str
    created_at: datetime
