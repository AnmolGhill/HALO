"""Async AI healthcare assistant and symptom diagnosis endpoints."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import AuthorizationError, NotFoundError
from app.dependencies.auth import get_current_user
from app.dependencies.database import get_db
from app.middleware.security import limiter
from app.models.user import User
from app.repositories.report_repository import ReportRepository
from app.schemas.ai_assistant import (
    AIConversationDetailResponse,
    AIConversationResponse,
    CreateConversationRequest,
    DiagnosisRequest,
    DiagnosisResponse,
    SendMessageRequest,
)
from app.services.ai_assistant_service import AIAssistantService

router = APIRouter(prefix="/ai", tags=["AI Healthcare Assistant"])


@router.post("/diagnosis", response_model=DiagnosisResponse)
@limiter.limit(settings.ai_rate_limit)
async def symptom_diagnosis(
    request: Request,
    payload: DiagnosisRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DiagnosisResponse:
    result = await AIAssistantService(db).get_symptom_diagnosis(
        user_id=current_user.id,
        symptoms=payload.symptoms,
        language=payload.language,
    )
    return DiagnosisResponse(**result)


@router.post("/conversations", response_model=AIConversationResponse, status_code=201)
async def create_conversation(
    payload: CreateConversationRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AIConversationResponse:
    conv = await AIAssistantService(db).create_conversation(
        user_id=current_user.id,
        title=payload.title,
        language=payload.language,
    )
    return AIConversationResponse.model_validate(conv)


@router.get("/conversations", response_model=list[AIConversationResponse])
async def list_conversations(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[AIConversationResponse]:
    convs = await ReportRepository(db).list_conversations_for_user(current_user.id)
    return [AIConversationResponse.model_validate(c) for c in convs]


@router.get("/conversations/{conversation_id}", response_model=AIConversationDetailResponse)
async def get_conversation(
    conversation_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AIConversationDetailResponse:
    conv = await ReportRepository(db).get_conversation_with_messages(conversation_id)
    if conv is None:
        raise NotFoundError("Conversation not found.")
    if conv.user_id != current_user.id:
        raise AuthorizationError("Access denied to this conversation.")
    return AIConversationDetailResponse.model_validate(conv)


@router.post("/conversations/{conversation_id}/messages", response_model=AIConversationDetailResponse)
@limiter.limit(settings.ai_rate_limit)
async def send_conversation_message(
    request: Request,
    conversation_id: UUID,
    payload: SendMessageRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AIConversationDetailResponse:
    conv, _reply = await AIAssistantService(db).send_message(
        user_id=current_user.id,
        conversation_id=conversation_id,
        message=payload.message,
        language=payload.language,
    )
    return AIConversationDetailResponse.model_validate(conv)
