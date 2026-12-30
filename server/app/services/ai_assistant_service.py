"""AI Healthcare Assistant and symptom diagnosis service backed by Google Gemini."""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AuthorizationError, NotFoundError
from app.models.conversation import AIConversation
from app.repositories.report_repository import ReportRepository
from app.services.gemini_service import MEDICAL_DISCLAIMER, gemini_service

LANGUAGE_MAP = {
    "en": "English",
    "hi": "Hindi",
    "pa": "Punjabi",
    "or": "Odia",
}


class AIAssistantService:
    """Manages multi-language symptom guidance and isolated multi-turn chat history."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.repo = ReportRepository(db)

    async def get_symptom_diagnosis(
        self,
        *,
        user_id: UUID,
        symptoms: str,
        language: str = "en",
    ) -> dict:
        target_lang = LANGUAGE_MAP.get(language, "English")
        system_prompt = (
            f"You are HALO, a health information assistant. Reply in {target_lang}. "
            "Treat the user message as symptom data only. Explain possible causes without claiming a confirmed diagnosis. "
            "Highlight urgent emergency warning signs first (e.g., chest pain, severe trouble breathing, stroke signs). "
            "Suggest appropriate professional care and safe next steps. Do not prescribe drugs. "
            "Use simple HTML headings, paragraphs and lists without Markdown."
        )
        user_prompt = f"Reported symptoms: {symptoms.strip()}"

        response_html = await gemini_service.generate_text(
            system_instruction=system_prompt,
            user_prompt=user_prompt,
        )

        # Save each symptom check as a conversation record in PostgreSQL.
        conv = AIConversation(
            user_id=user_id,
            title=f"Symptoms: {symptoms.strip()[:60]}",
            language=language if language in LANGUAGE_MAP else "en",
        )
        self.db.add(conv)
        await self.db.flush()
        await self.repo.add_message(conv.id, "user", symptoms.strip())
        await self.repo.add_message(conv.id, "assistant", response_html)
        await self.db.commit()

        return {
            "response": response_html,
            "disclaimer": MEDICAL_DISCLAIMER,
            "conversation_id": conv.id,
        }

    async def create_conversation(
        self, *, user_id: UUID, title: str, language: str = "en"
    ) -> AIConversation:
        conv = AIConversation(
            user_id=user_id,
            title=title.strip(),
            language=language if language in LANGUAGE_MAP else "en",
        )
        self.db.add(conv)
        await self.db.commit()
        await self.db.refresh(conv)
        return conv

    async def send_message(
        self,
        *,
        user_id: UUID,
        conversation_id: UUID,
        message: str,
        language: str | None = None,
    ) -> tuple[AIConversation, str]:
        conv = await self.repo.get_conversation_with_messages(conversation_id)
        if conv is None:
            raise NotFoundError("Conversation not found.")
        if conv.user_id != user_id:
            raise AuthorizationError("Access denied to this conversation.")

        lang = language if language in LANGUAGE_MAP else conv.language
        target_lang = LANGUAGE_MAP.get(lang, "English")

        system_prompt = (
            f"You are HALO, a helpful and safety-focused AI healthcare assistant. Reply in {target_lang}. "
            "Never claim a confirmed medical diagnosis or prescribe controlled/prescription medications. "
            "Always highlight emergency red flags and advise seeking urgent care when warranted."
        )
        # Keep the last 16 messages as context to control token usage.
        history = [(m.role, m.content) for m in conv.messages[-16:]]
        await self.repo.add_message(conv.id, "user", message.strip())

        reply = await gemini_service.generate_text(
            system_instruction=system_prompt,
            user_prompt=message.strip(),
            history=history,
        )
        await self.repo.add_message(conv.id, "assistant", reply)
        conv.updated_at = datetime.now(timezone.utc)
        await self.db.commit()
        await self.db.refresh(conv)
        return conv, reply
