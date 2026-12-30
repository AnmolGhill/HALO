"""AI healthcare assistant and symptom diagnosis schemas."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class DiagnosisRequest(BaseModel):
    symptoms: str = Field(..., min_length=1, max_length=4000)
    language: str = Field(default="en", max_length=16)


class DiagnosisResponse(BaseModel):
    response: str
    disclaimer: str
    conversation_id: UUID | None = None


class CreateConversationRequest(BaseModel):
    title: str = Field(default="Health Consultation", min_length=1, max_length=200)
    language: str = Field(default="en", max_length=16)


class SendMessageRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=4000)
    language: str | None = Field(default=None, max_length=16)


class AIMessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    conversation_id: UUID
    role: str
    content: str
    created_at: datetime


class AIConversationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    title: str
    language: str
    created_at: datetime
    updated_at: datetime


class AIConversationDetailResponse(AIConversationResponse):
    messages: list[AIMessageResponse] = Field(default_factory=list)
