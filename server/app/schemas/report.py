"""Medical report and medical image schemas."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class ReportParameter(BaseModel):
    name: str
    value: str
    unit: str | None = None
    reference_range: str | None = None
    status: str = "normal"  # normal | high | low | critical | unknown


class TerminologyExplanation(BaseModel):
    term: str
    explanation: str


class ReportAnalysisResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    report_id: UUID
    summary: str
    parameters: list[dict]
    abnormal_findings: list[dict]
    terminology_explanations: list[dict]
    lifestyle_recommendations: list[str]
    doctor_consultation_recommendation: str
    disclaimer: str
    model_used: str
    created_at: datetime


class MedicalReportResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    original_filename: str
    mime_type: str
    file_size_bytes: int
    status: str
    created_at: datetime
    updated_at: datetime
    analysis: ReportAnalysisResponse | None = None


class MedicalImageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    original_filename: str
    mime_type: str
    file_size_bytes: int
    category_hint: str | None
    predicted_label: str
    confidence_score: float | None
    classification_details: dict
    disclaimer: str
    model_used: str
    created_at: datetime
