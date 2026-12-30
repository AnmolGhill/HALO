"""Medicine interaction checker backed by a verified PostgreSQL reference table.

Safety rule:
Interactions are looked up strictly in ``medicine_interaction_references`` so
the system never fabricates unverified drug interactions with an LLM.
"""

from __future__ import annotations

from itertools import combinations
from uuid import UUID

from fastapi import UploadFile
from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.medicine import MedicineCheckRecord, MedicineInteractionReference
from app.schemas.medicine import MedicineImageAnalysisResponse, MedicineInteractionRequest
from app.services.gemini_service import MEDICAL_DISCLAIMER, gemini_service
from app.services.report_service import validate_image_integrity
from app.utils.file_handler import ALLOWED_IMAGE_SIGNATURES, read_and_validate_upload
from app.utils.validators import normalize_medicine_name

SEED_INTERACTIONS: list[dict[str, str]] = [
    {
        "drug_a": "warfarin",
        "drug_b": "aspirin",
        "severity": "MAJOR",
        "summary": "Increased risk of serious bleeding.",
        "clinical_effect": "Additive anticoagulant and antiplatelet effects elevate gastrointestinal and systemic bleeding risk.",
        "recommendation": "Do not combine without explicit physician supervision and INR monitoring.",
        "source": "FDA / Clinical Anticoagulation Guidelines",
    },
    {
        "drug_a": "warfarin",
        "drug_b": "ibuprofen",
        "severity": "MAJOR",
        "summary": "Markedly increased bleeding risk and potential INR elevation.",
        "clinical_effect": "NSAIDs impair platelet function, irritate gastric mucosa, and may raise warfarin levels.",
        "recommendation": "Consult a physician or pharmacist before using NSAIDs with warfarin.",
        "source": "FDA Drug Safety Reference",
    },
    {
        "drug_a": "aspirin",
        "drug_b": "ibuprofen",
        "severity": "MODERATE",
        "summary": "Reduced cardioprotective effect of aspirin and increased GI irritation.",
        "clinical_effect": "Ibuprofen can competitively block aspirin binding to COX-1 on platelets.",
        "recommendation": "Ask a doctor or pharmacist about timing or alternative pain relief.",
        "source": "FDA Information for Healthcare Professionals",
    },
    {
        "drug_a": "metformin",
        "drug_b": "alcohol",
        "severity": "MODERATE",
        "summary": "Elevated risk of lactic acidosis and blood sugar fluctuations.",
        "clinical_effect": "Excess alcohol inhibits hepatic gluconeogenesis and impairs lactate clearance.",
        "recommendation": "Avoid excessive alcohol consumption and review safe limits with your clinician.",
        "source": "FDA Metformin Prescribing Information",
    },
    {
        "drug_a": "sildenafil",
        "drug_b": "nitroglycerin",
        "severity": "CONTRAINDICATED",
        "summary": "Severe, potentially life-threatening drop in blood pressure.",
        "clinical_effect": "Synergistic vasodilation via nitric oxide / cGMP pathway causes profound hypotension.",
        "recommendation": "Strictly avoid combining. Seek urgent medical guidance if taken together.",
        "source": "FDA Boxed Contraindication",
    },
    {
        "drug_a": "lisinopril",
        "drug_b": "ibuprofen",
        "severity": "MODERATE",
        "summary": "Decreased blood pressure lowering effect and kidney stress.",
        "clinical_effect": "NSAIDs inhibit renal prostaglandins, reducing ACE inhibitor efficacy and risking acute kidney injury.",
        "recommendation": "Consult your doctor before regular NSAID use while taking ACE inhibitors.",
        "source": "Clinical Nephrology / AHA Guidance",
    },
    {
        "drug_a": "lisinopril",
        "drug_b": "potassium",
        "severity": "MODERATE",
        "summary": "Risk of elevated blood potassium (hyperkalemia).",
        "clinical_effect": "ACE inhibitors reduce aldosterone, decreasing renal potassium excretion.",
        "recommendation": "Monitor serum potassium and consult a clinician before using supplements.",
        "source": "FDA Lisinopril Prescribing Information",
    },
    {
        "drug_a": "fluoxetine",
        "drug_b": "tramadol",
        "severity": "MAJOR",
        "summary": "Increased risk of serotonin syndrome and seizures.",
        "clinical_effect": "Both agents increase serotonergic activity; fluoxetine also inhibits CYP2D6 activation of tramadol.",
        "recommendation": "Require physician review before co-prescribing or using together.",
        "source": "FDA Serotonin Syndrome Safety Reference",
    },
    {
        "drug_a": "simvastatin",
        "drug_b": "amiodarone",
        "severity": "MAJOR",
        "summary": "Increased risk of muscle toxicity (myopathy / rhabdomyolysis).",
        "clinical_effect": "Amiodarone inhibits CYP3A4 metabolism of simvastatin, raising systemic exposure.",
        "recommendation": "Physician dose restriction or statin switch is required.",
        "source": "FDA Simvastatin Dose Limitation",
    },
    {
        "drug_a": "clarithromycin",
        "drug_b": "simvastatin",
        "severity": "CONTRAINDICATED",
        "summary": "High risk of severe muscle injury (rhabdomyolysis).",
        "clinical_effect": "Strong CYP3A4 inhibition markedly increases simvastatin serum levels.",
        "recommendation": "Do not take together; discuss an alternative antibiotic or holding the statin with a clinician.",
        "source": "FDA Contraindication Reference",
    },
]

_SEVERITY_RANK = {
    "NONE_KNOWN": 0,
    "MINOR": 1,
    "MODERATE": 2,
    "MAJOR": 3,
    "CONTRAINDICATED": 4,
}


async def seed_medicine_interactions(db: AsyncSession) -> None:
    """Idempotently insert known FDA-documented interaction pairs into Neon PostgreSQL."""
    existing = await db.execute(
        select(MedicineInteractionReference.drug_a, MedicineInteractionReference.drug_b)
    )
    existing_pairs = {(row[0], row[1]) for row in existing.all()}
    added = False
    for item in SEED_INTERACTIONS:
        a, b = sorted([item["drug_a"], item["drug_b"]])
        if (a, b) not in existing_pairs:
            db.add(
                MedicineInteractionReference(
                    drug_a=a,
                    drug_b=b,
                    severity=item["severity"],
                    summary=item["summary"],
                    clinical_effect=item["clinical_effect"],
                    recommendation=item["recommendation"],
                    source=item["source"],
                )
            )
            added = True
    if added:
        await db.commit()


class MedicineService:
    """Checks drug-drug interactions from PostgreSQL and analyzes medicine packaging photos."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def check_interactions(
        self,
        *,
        user_id: UUID,
        payload: MedicineInteractionRequest,
    ) -> MedicineCheckRecord:
        normalized = sorted({normalize_medicine_name(m) for m in payload.medicines if m.strip()})
        if len(normalized) < 2:
            normalized = [normalize_medicine_name(m) for m in payload.medicines]

        pairs = [tuple(sorted(pair)) for pair in combinations(normalized, 2)]
        findings: list[dict] = []
        if pairs:
            conditions = [
                and_(
                    MedicineInteractionReference.drug_a == a,
                    MedicineInteractionReference.drug_b == b,
                )
                for a, b in pairs
            ]
            result = await self.db.execute(
                select(MedicineInteractionReference).where(or_(*conditions))
            )
            rows = result.scalars().all()
            for row in rows:
                findings.append(
                    {
                        "drug_a": row.drug_a,
                        "drug_b": row.drug_b,
                        "severity": row.severity,
                        "summary": row.summary,
                        "clinical_effect": row.clinical_effect,
                        "recommendation": row.recommendation,
                        "source": row.source,
                    }
                )

        overall = "NONE_KNOWN"
        for f in findings:
            if _SEVERITY_RANK.get(f["severity"], 0) > _SEVERITY_RANK.get(overall, 0):
                overall = f["severity"]

        if findings:
            explanation = (
                f"Found {len(findings)} documented interaction(s) in the HALO verified clinical "
                f"reference dataset (highest severity: {overall}). Please review these combinations "
                "with a licensed pharmacist or physician before making any changes."
            )
        else:
            explanation = (
                "No documented interactions were found among these medicines inside HALO's current "
                "verified reference dataset. Absence of a match does NOT guarantee safety—always "
                "verify full prescriptions, dosages, and supplements with a pharmacist or physician."
            )

        record = MedicineCheckRecord(
            user_id=user_id,
            medicines_queried=normalized,
            interactions_found=findings,
            overall_severity=overall,
            explanation=explanation,
        )
        self.db.add(record)
        await self.db.commit()
        await self.db.refresh(record)
        return record

    async def analyze_medicine_image(self, upload: UploadFile) -> MedicineImageAnalysisResponse:
        from app.core.config import settings

        content, detected_mime, _name, _checksum = await read_and_validate_upload(
            upload,
            allowed_mimes=ALLOWED_IMAGE_SIGNATURES,
            max_bytes=settings.max_upload_bytes,
        )
        validate_image_integrity(content)

        system_instruction = (
            "You are HALO's medicine packaging information assistant. "
            "If the medicine name/label is not clearly readable, state 'Unidentified — please retake photo' "
            "and do NOT guess or fabricate dosage instructions. Return ONLY valid JSON with keys: "
            "name (string), genericName (string), manufacturer (string), uses (array of strings), "
            "dosage ({adults, children, maxDaily}), sideEffects (array of strings), warnings (array of strings)."
        )
        prompt = "Read the medicine label from this photo and summarize its general factual reference information."
        raw = await gemini_service.generate_with_media(
            system_instruction=system_instruction,
            user_prompt=prompt,
            media_bytes=content,
            mime_type=detected_mime,
        )
        parsed = gemini_service.parse_json_response(raw)
        dosage_raw = parsed.get("dosage") if isinstance(parsed.get("dosage"), dict) else {}

        return MedicineImageAnalysisResponse(
            name=str(parsed.get("name") or "Unidentified Medication"),
            genericName=str(parsed.get("genericName") or "Verify on packaging"),
            manufacturer=str(parsed.get("manufacturer") or "Not clearly visible"),
            uses=parsed.get("uses") if isinstance(parsed.get("uses"), list) else [],
            dosage={
                "adults": str(dosage_raw.get("adults") or "Follow label or physician instructions."),
                "children": str(dosage_raw.get("children") or "Consult a pediatrician before use."),
                "maxDaily": str(dosage_raw.get("maxDaily") or "Check official packaging."),
            },
            sideEffects=parsed.get("sideEffects") if isinstance(parsed.get("sideEffects"), list) else [],
            warnings=parsed.get("warnings")
            if isinstance(parsed.get("warnings"), list)
            else ["Always verify medication identity and dose with a licensed pharmacist."],
            disclaimer=MEDICAL_DISCLAIMER,
        )
