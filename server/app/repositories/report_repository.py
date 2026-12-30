"""Async medical reports, images, health predictions, and AI conversations repository."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.conversation import AIConversation, AIMessage
from app.models.medical_report import (
    HealthPrediction,
    MedicalImageRecord,
    MedicalReport,
)
from app.models.medicine import MedicineCheckRecord


class ReportRepository:
    """Async data-access layer for medical AI records in Neon PostgreSQL."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def list_reports_for_user(self, user_id: UUID, limit: int = 50) -> list[MedicalReport]:
        result = await self.db.execute(
            select(MedicalReport)
            .options(selectinload(MedicalReport.analysis))
            .where(MedicalReport.user_id == user_id)
            .order_by(MedicalReport.created_at.desc())
            .limit(limit)
        )
        return list(result.scalars().all())

    async def get_report_by_id(self, report_id: UUID) -> MedicalReport | None:
        result = await self.db.execute(
            select(MedicalReport)
            .options(selectinload(MedicalReport.analysis))
            .where(MedicalReport.id == report_id)
        )
        return result.scalar_one_or_none()

    async def list_images_for_user(self, user_id: UUID, limit: int = 50) -> list[MedicalImageRecord]:
        result = await self.db.execute(
            select(MedicalImageRecord)
            .where(MedicalImageRecord.user_id == user_id)
            .order_by(MedicalImageRecord.created_at.desc())
            .limit(limit)
        )
        return list(result.scalars().all())

    async def list_predictions_for_user(self, user_id: UUID, limit: int = 50) -> list[HealthPrediction]:
        result = await self.db.execute(
            select(HealthPrediction)
            .where(HealthPrediction.user_id == user_id)
            .order_by(HealthPrediction.created_at.desc())
            .limit(limit)
        )
        return list(result.scalars().all())

    async def list_medicine_checks_for_user(
        self, user_id: UUID, limit: int = 50
    ) -> list[MedicineCheckRecord]:
        result = await self.db.execute(
            select(MedicineCheckRecord)
            .where(MedicineCheckRecord.user_id == user_id)
            .order_by(MedicineCheckRecord.created_at.desc())
            .limit(limit)
        )
        return list(result.scalars().all())

    async def list_conversations_for_user(self, user_id: UUID, limit: int = 50) -> list[AIConversation]:
        result = await self.db.execute(
            select(AIConversation)
            .where(AIConversation.user_id == user_id)
            .order_by(AIConversation.updated_at.desc())
            .limit(limit)
        )
        return list(result.scalars().all())

    async def get_conversation_with_messages(self, conversation_id: UUID) -> AIConversation | None:
        result = await self.db.execute(
            select(AIConversation)
            .options(selectinload(AIConversation.messages))
            .where(AIConversation.id == conversation_id)
        )
        return result.scalar_one_or_none()

    async def add_message(self, conversation_id: UUID, role: str, content: str) -> AIMessage:
        msg = AIMessage(conversation_id=conversation_id, role=role, content=content)
        self.db.add(msg)
        await self.db.flush()
        return msg
