"""Medicine interaction and medicine image recognition schemas."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class MedicineInteractionRequest(BaseModel):
    medicines: list[str] = Field(..., min_length=2, max_length=20)
    notes: str | None = Field(default=None, max_length=500)


class InteractionFinding(BaseModel):
    drug_a: str
    drug_b: str
    severity: str
    summary: str
    clinical_effect: str
    recommendation: str
    source: str


class MedicineInteractionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    medicines_queried: list[str]
    interactions_found: list[dict]
    overall_severity: str
    explanation: str
    unchecked_note: str
    disclaimer: str
    created_at: datetime


class MedicineImageAnalysisResponse(BaseModel):
    success: bool = True
    name: str
    genericName: str
    manufacturer: str
    uses: list[str]
    dosage: dict[str, str]
    sideEffects: list[str]
    warnings: list[str]
    disclaimer: str
