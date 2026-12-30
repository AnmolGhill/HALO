"""Medical report extraction, AI analysis, and medical image classification services."""

from __future__ import annotations

import io
from uuid import UUID

from fastapi import UploadFile
from PIL import Image, UnidentifiedImageError
from pypdf import PdfReader
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import HaloException
from app.models.medical_report import (
    MedicalImageRecord,
    MedicalReport,
    MedicalReportAnalysis,
)
from app.services.gemini_service import MEDICAL_DISCLAIMER, gemini_service
from app.utils.file_handler import (
    ALLOWED_IMAGE_SIGNATURES,
    ALLOWED_REPORT_MIMES,
    read_and_validate_upload,
    save_upload_bytes,
)


def extract_pdf_text(content: bytes) -> str:
    """Extract text from up to 25 PDF pages for Gemini report analysis."""
    try:
        reader = PdfReader(io.BytesIO(content))
        pages = [page.extract_text() or "" for page in reader.pages[:25]]
        return "\n".join(pages).strip()[:30000]
    except Exception:
        return ""


def validate_image_integrity(content: bytes) -> tuple[int, int]:
    """Verify uploaded bytes decode as a real image and return ``(width, height)``."""
    try:
        with Image.open(io.BytesIO(content)) as img:
            img.verify()
        with Image.open(io.BytesIO(content)) as img:
            return img.size
    except (UnidentifiedImageError, OSError) as exc:
        raise HaloException(
            "Uploaded file is not a valid or readable image.",
            status_code=400,
            error_code="CORRUPT_IMAGE",
        ) from exc


class ReportService:
    """Handles medical report uploads, structured Gemini analysis, and image triage."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def upload_and_analyze_report(
        self,
        *,
        user_id: UUID,
        upload: UploadFile,
    ) -> MedicalReport:
        content, detected_mime, original_name, checksum = await read_and_validate_upload(
            upload,
            allowed_mimes=ALLOWED_REPORT_MIMES,
            max_bytes=settings.max_upload_bytes,
        )

        extracted_text = ""
        if detected_mime == "application/pdf":
            extracted_text = extract_pdf_text(content)
        else:
            validate_image_integrity(content)

        stored_path = save_upload_bytes(content, detected_mime, subdir="reports")

        report = MedicalReport(
            user_id=user_id,
            original_filename=original_name,
            stored_filename=stored_path,
            mime_type=detected_mime,
            file_size_bytes=len(content),
            sha256_checksum=checksum,
            extracted_text=extracted_text or None,
            status="PROCESSING",
        )
        self.db.add(report)
        await self.db.flush()

        system_instruction = (
            "You are HALO, a careful medical report explanation assistant. "
            "Never claim a confirmed medical diagnosis or prescribe medication. "
            "Return ONLY valid JSON with these exact keys: "
            "summary (string), "
            "parameters (array of objects: {name, value, unit, reference_range, status}), "
            "abnormal_findings (array of objects: {parameter, finding, severity}), "
            "terminology_explanations (array of objects: {term, explanation}), "
            "lifestyle_recommendations (array of strings), "
            "doctor_consultation_recommendation (string)."
        )

        prompt = (
            "Analyze the provided medical report carefully. Extract measurable parameters, "
            "highlight abnormal values compared to standard reference ranges, explain medical terms "
            "in plain language, provide safe general lifestyle suggestions, and advise when to consult "
            "a doctor. Do not fabricate values that are not present in the report."
        )
        if extracted_text:
            prompt += f"\n\nExtracted report text:\n{extracted_text}"

        model_used = settings.gemini_model
        parsed: dict = {}
        try:
            if extracted_text and detected_mime == "application/pdf":
                raw = await gemini_service.generate_text(
                    system_instruction=system_instruction,
                    user_prompt=prompt,
                )
            else:
                raw = await gemini_service.generate_with_media(
                    system_instruction=system_instruction,
                    user_prompt=prompt,
                    media_bytes=content,
                    mime_type=detected_mime,
                )
            parsed = gemini_service.parse_json_response(raw) or {"summary": raw}
            report.status = "ANALYZED"
        except HaloException:
            # Keep the uploaded report safely stored in PostgreSQL even if Gemini is offline.
            report.status = "PENDING_AI"
            model_used = "unavailable"
            parsed = {
                "summary": (
                    "Report uploaded and stored securely. AI analysis is currently unavailable "
                    "because Gemini is not configured or temporarily unreachable."
                ),
                "parameters": [],
                "abnormal_findings": [],
                "terminology_explanations": [],
                "lifestyle_recommendations": [],
                "doctor_consultation_recommendation": (
                    "Please review this medical report directly with a qualified healthcare professional."
                ),
            }

        analysis = MedicalReportAnalysis(
            report_id=report.id,
            summary=str(parsed.get("summary") or "Summary unavailable."),
            parameters=parsed.get("parameters") if isinstance(parsed.get("parameters"), list) else [],
            abnormal_findings=(
                parsed.get("abnormal_findings")
                if isinstance(parsed.get("abnormal_findings"), list)
                else []
            ),
            terminology_explanations=(
                parsed.get("terminology_explanations")
                if isinstance(parsed.get("terminology_explanations"), list)
                else []
            ),
            lifestyle_recommendations=(
                parsed.get("lifestyle_recommendations")
                if isinstance(parsed.get("lifestyle_recommendations"), list)
                else []
            ),
            doctor_consultation_recommendation=str(
                parsed.get("doctor_consultation_recommendation")
                or "Discuss these results with your physician for proper clinical interpretation."
            ),
            disclaimer=MEDICAL_DISCLAIMER,
            model_used=model_used,
        )
        self.db.add(analysis)
        await self.db.commit()
        await self.db.refresh(report)
        await self.db.refresh(analysis)
        report.analysis = analysis
        return report

    async def classify_medical_image(
        self,
        *,
        user_id: UUID,
        upload: UploadFile,
        category_hint: str | None = None,
    ) -> MedicalImageRecord:
        content, detected_mime, original_name, _checksum = await read_and_validate_upload(
            upload,
            allowed_mimes=ALLOWED_IMAGE_SIGNATURES,
            max_bytes=settings.max_upload_bytes,
        )
        width, height = validate_image_integrity(content)
        stored_path = save_upload_bytes(content, detected_mime, subdir="medical_images")

        system_instruction = (
            "You are HALO's medical image triage assistant. Note: you are a general multimodal model "
            "and NOT a cleared diagnostic radiology/dermatology device. Return ONLY valid JSON with: "
            "predicted_label (string), confidence_score (number 0.0-1.0 representing visual certainty), "
            "observations (array of strings), differential_considerations (array of strings), "
            "recommended_next_steps (string)."
        )
        hint_text = f" Category hint from user: {category_hint}." if category_hint else ""
        prompt = (
            f"Inspect this medical image carefully.{hint_text} "
            "Provide a cautious preliminary label, estimated confidence, key visual observations, "
            "and recommend professional medical evaluation."
        )

        raw = await gemini_service.generate_with_media(
            system_instruction=system_instruction,
            user_prompt=prompt,
            media_bytes=content,
            mime_type=detected_mime,
        )
        parsed = gemini_service.parse_json_response(raw)

        conf = parsed.get("confidence_score")
        confidence_val = float(conf) if isinstance(conf, (int, float)) else None
        if confidence_val is not None:
            confidence_val = max(0.0, min(1.0, round(confidence_val, 3)))

        record = MedicalImageRecord(
            user_id=user_id,
            original_filename=original_name,
            stored_filename=stored_path,
            mime_type=detected_mime,
            file_size_bytes=len(content),
            category_hint=category_hint,
            predicted_label=str(parsed.get("predicted_label") or "Preliminary review required")[:200],
            confidence_score=confidence_val,
            classification_details={
                "dimensions": {"width": width, "height": height},
                "observations": parsed.get("observations", []),
                "differential_considerations": parsed.get("differential_considerations", []),
                "recommended_next_steps": parsed.get(
                    "recommended_next_steps",
                    "Please consult a specialist for a clinical assessment.",
                ),
            },
            disclaimer=MEDICAL_DISCLAIMER,
            model_used=settings.gemini_model,
        )
        self.db.add(record)
        await self.db.commit()
        await self.db.refresh(record)
        return record
