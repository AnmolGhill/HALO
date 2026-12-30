"""Modern Google Gemini SDK (`google-genai`) wrapper with strict server-side key isolation and retry handling."""

from __future__ import annotations

import asyncio
import json
import re
from typing import Any

from google import genai
from google.genai import types

from app.core.config import settings
from app.core.exceptions import ExternalServiceError
from app.core.logging import get_logger

logger = get_logger("halo.gemini")

MEDICAL_DISCLAIMER = (
    "This AI-generated output is for informational purposes only and is not a confirmed medical "
    "diagnosis or prescription. Always consult a qualified healthcare professional."
)

_JSON_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE | re.MULTILINE)


class GeminiService:
    """Centralized backend-only gateway to Google Gemini."""

    def __init__(self) -> None:
        self._client: genai.Client | None = None

    def _get_client(self) -> genai.Client:
        if not settings.gemini_configured:
            raise ExternalServiceError(
                "Gemini AI is not configured on the server. Set GEMINI_API_KEY in server/.env.",
                status_code=503,
            )
        if self._client is None:
            self._client = genai.Client(api_key=settings.gemini_api_key.strip())
        return self._client

    async def generate_text(
        self,
        *,
        system_instruction: str,
        user_prompt: str,
        history: list[tuple[str, str]] | None = None,
        temperature: float = 0.3,
        max_output_tokens: int = 2048,
    ) -> str:
        """Generate text asynchronously with bounded retries on transient errors."""
        client = self._get_client()

        contents: list[types.Content] = []
        if history:
            for role, text in history:
                gemini_role = "model" if role == "assistant" else "user"
                contents.append(types.Content(role=gemini_role, parts=[types.Part.from_text(text=text)]))
        contents.append(types.Content(role="user", parts=[types.Part.from_text(text=user_prompt)]))

        config = types.GenerateContentConfig(
            system_instruction=system_instruction,
            temperature=temperature,
            max_output_tokens=max_output_tokens,
        )

        if settings.environment != "production" and settings.debug_prompts:
            logger.debug("Gemini request dispatched", extra={"action": "gemini.generate_text"})

        last_exc: Exception | None = None
        for attempt in range(3):
            try:
                response = await asyncio.wait_for(
                    client.aio.models.generate_content(
                        model=settings.gemini_model,
                        contents=contents,
                        config=config,
                    ),
                    timeout=settings.gemini_timeout_seconds,
                )
                text = (response.text or "").strip()
                if not text:
                    raise ExternalServiceError("AI service returned an empty response.", status_code=502)
                return text
            except ExternalServiceError:
                raise
            except TimeoutError as exc:
                last_exc = exc
                logger.warning("Gemini request timed out", extra={"action": "gemini.timeout"})
                if attempt >= 1:
                    raise ExternalServiceError(
                        "Gemini took too long to respond. Please try again.", status_code=504
                    ) from exc
            except Exception as exc:
                last_exc = exc
                msg = str(exc).lower()
                if "429" in msg or "quota" in msg or "rate" in msg:
                    raise ExternalServiceError(
                        "Gemini quota or rate limit reached. Please try again later.",
                        status_code=429,
                    ) from exc
                if any(code in msg for code in ("502", "503", "504", "unavailable")) and attempt < 2:
                    await asyncio.sleep(1.0 * (2**attempt))
                    continue
                logger.warning("Gemini invocation failed", extra={"action": "gemini.error"})
                raise ExternalServiceError(
                    "Gemini could not complete the request. Please try again later.",
                    status_code=502,
                ) from exc

        raise ExternalServiceError(
            "Gemini is currently busy. Please try again shortly.", status_code=503
        ) from last_exc

    async def generate_with_media(
        self,
        *,
        system_instruction: str,
        user_prompt: str,
        media_bytes: bytes,
        mime_type: str,
        temperature: float = 0.2,
    ) -> str:
        """Analyze an image or PDF bytes with Gemini Vision / Multimodal."""
        client = self._get_client()
        contents = [
            types.Content(
                role="user",
                parts=[
                    types.Part.from_bytes(data=media_bytes, mime_type=mime_type),
                    types.Part.from_text(text=user_prompt),
                ],
            )
        ]
        config = types.GenerateContentConfig(
            system_instruction=system_instruction,
            temperature=temperature,
            max_output_tokens=2048,
        )
        try:
            response = await asyncio.wait_for(
                client.aio.models.generate_content(
                    model=settings.gemini_model,
                    contents=contents,
                    config=config,
                ),
                timeout=settings.gemini_timeout_seconds,
            )
            text = (response.text or "").strip()
            if not text:
                raise ExternalServiceError("AI service returned an empty response.", status_code=502)
            return text
        except ExternalServiceError:
            raise
        except TimeoutError as exc:
            raise ExternalServiceError(
                "Gemini took too long to analyze the file. Please try again.", status_code=504
            ) from exc
        except Exception as exc:
            logger.warning("Gemini media analysis failed", extra={"action": "gemini.media_error"})
            raise ExternalServiceError(
                "Gemini could not analyze the uploaded file.", status_code=502
            ) from exc

    @staticmethod
    def parse_json_response(raw_text: str) -> dict[str, Any]:
        """Safely parse a JSON object returned by Gemini, stripping markdown fences if present."""
        cleaned = _JSON_FENCE_RE.sub("", raw_text).strip()
        try:
            parsed = json.loads(cleaned)
            return parsed if isinstance(parsed, dict) else {"raw": parsed}
        except json.JSONDecodeError:
            match = re.search(r"\{.*\}", cleaned, re.DOTALL)
            if match:
                try:
                    parsed = json.loads(match.group(0))
                    return parsed if isinstance(parsed, dict) else {"raw": parsed}
                except json.JSONDecodeError:
                    pass
            return {}


gemini_service = GeminiService()
