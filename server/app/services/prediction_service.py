"""Explainable health risk estimation service (clearly distinct from medical diagnosis)."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.medical_report import HealthPrediction
from app.schemas.prediction import HealthRiskPredictionRequest

PREDICTION_DISCLAIMER = (
    "This is an estimated wellness risk indicator based on general public-health thresholds. "
    "It is NOT a medical diagnosis. Discuss abnormal metrics with a qualified healthcare professional."
)


def compute_risk_assessment(payload: HealthRiskPredictionRequest) -> dict:
    height_m = payload.height_cm / 100.0
    bmi = round(payload.weight_kg / (height_m * height_m), 1)

    score = 0.0
    factors: list[dict] = []
    recommendations: list[str] = []

    # Age
    if payload.age >= 65:
        score += 20
        factors.append({
            "factor": "Age",
            "value": f"{payload.age} years",
            "impact": "high",
            "points": 20,
            "explanation": "Cardiometabolic risk increases significantly after age 65.",
        })
    elif payload.age >= 45:
        score += 10
        factors.append({
            "factor": "Age",
            "value": f"{payload.age} years",
            "impact": "moderate",
            "points": 10,
            "explanation": "Routine preventive screening is recommended from age 45.",
        })
    else:
        factors.append({
            "factor": "Age",
            "value": f"{payload.age} years",
            "impact": "low",
            "points": 0,
            "explanation": "Baseline age risk is low.",
        })

    # BMI
    if bmi >= 30:
        score += 20
        factors.append({
            "factor": "BMI",
            "value": f"{bmi} kg/m²",
            "impact": "high",
            "points": 20,
            "explanation": "BMI in the obese range (≥30) raises cardiovascular and metabolic risk.",
        })
        recommendations.append("Consider consulting a physician or dietitian for a sustainable weight management plan.")
    elif bmi >= 25:
        score += 10
        factors.append({
            "factor": "BMI",
            "value": f"{bmi} kg/m²",
            "impact": "moderate",
            "points": 10,
            "explanation": "BMI in the overweight range (25–29.9) modestly raises metabolic risk.",
        })
        recommendations.append("Balance nutrition and maintain regular aerobic and strength exercise.")
    elif bmi < 18.5:
        score += 8
        factors.append({
            "factor": "BMI",
            "value": f"{bmi} kg/m²",
            "impact": "moderate",
            "points": 8,
            "explanation": "BMI below 18.5 may indicate undernutrition or underlying health issues.",
        })
        recommendations.append("Discuss healthy weight support and nutrient intake with a healthcare provider.")
    else:
        factors.append({
            "factor": "BMI",
            "value": f"{bmi} kg/m²",
            "impact": "low",
            "points": 0,
            "explanation": "BMI is within the standard healthy range (18.5–24.9).",
        })

    # Blood pressure
    if payload.systolic_bp is not None and payload.diastolic_bp is not None:
        if payload.systolic_bp >= 140 or payload.diastolic_bp >= 90:
            score += 22
            factors.append({
                "factor": "Blood Pressure",
                "value": f"{payload.systolic_bp}/{payload.diastolic_bp} mmHg",
                "impact": "high",
                "points": 22,
                "explanation": "Reading is in the Stage 2 hypertension range.",
            })
            recommendations.append("Schedule a medical appointment to recheck and manage elevated blood pressure.")
        elif payload.systolic_bp >= 130 or payload.diastolic_bp >= 80:
            score += 12
            factors.append({
                "factor": "Blood Pressure",
                "value": f"{payload.systolic_bp}/{payload.diastolic_bp} mmHg",
                "impact": "moderate",
                "points": 12,
                "explanation": "Reading is in the elevated / Stage 1 hypertension range.",
            })
            recommendations.append("Monitor blood pressure periodically and reduce excess dietary sodium.")
        else:
            factors.append({
                "factor": "Blood Pressure",
                "value": f"{payload.systolic_bp}/{payload.diastolic_bp} mmHg",
                "impact": "low",
                "points": 0,
                "explanation": "Blood pressure reading is within normal adult range.",
            })

    # Fasting glucose
    if payload.fasting_glucose_mg_dl is not None:
        if payload.fasting_glucose_mg_dl >= 126:
            score += 20
            factors.append({
                "factor": "Fasting Glucose",
                "value": f"{payload.fasting_glucose_mg_dl} mg/dL",
                "impact": "high",
                "points": 20,
                "explanation": "Fasting glucose ≥126 mg/dL warrants prompt clinical evaluation.",
            })
            recommendations.append("Consult a clinician for confirmatory HbA1c and diabetes screening.")
        elif payload.fasting_glucose_mg_dl >= 100:
            score += 10
            factors.append({
                "factor": "Fasting Glucose",
                "value": f"{payload.fasting_glucose_mg_dl} mg/dL",
                "impact": "moderate",
                "points": 10,
                "explanation": "Fasting glucose 100–125 mg/dL falls in the prediabetes range.",
            })
            recommendations.append("Limit refined sugars and schedule routine metabolic follow-up.")

    # Smoking
    if payload.smoker:
        score += 18
        factors.append({
            "factor": "Smoking Status",
            "value": "Current smoker",
            "impact": "high",
            "points": 18,
            "explanation": "Tobacco use is one of the strongest modifiable cardiovascular risk factors.",
        })
        recommendations.append("Ask your doctor about structured smoking-cessation support programs.")

    # Physical activity
    if payload.physical_activity_minutes_per_week < 75:
        score += 10
        factors.append({
            "factor": "Physical Activity",
            "value": f"{payload.physical_activity_minutes_per_week} min/week",
            "impact": "moderate",
            "points": 10,
            "explanation": "Below WHO-recommended 150 minutes/week of moderate aerobic activity.",
        })
        recommendations.append("Aim to build gradually toward 150 minutes of moderate activity per week.")

    # Family history
    if payload.family_history_cardiovascular:
        score += 8
        factors.append({
            "factor": "Family History (Cardiovascular)",
            "value": "Yes",
            "impact": "moderate",
            "points": 8,
            "explanation": "Family history elevates baseline preventive-screening priority.",
        })
    if payload.family_history_diabetes:
        score += 6
        factors.append({
            "factor": "Family History (Diabetes)",
            "value": "Yes",
            "impact": "moderate",
            "points": 6,
            "explanation": "Family history increases long-term metabolic screening importance.",
        })

    bounded_score = min(100.0, round(score, 1))
    if bounded_score >= 50:
        category = "HIGH"
        summary = "Multiple elevated risk factors were identified. Schedule a preventive consultation with a healthcare provider."
    elif bounded_score >= 25:
        category = "MODERATE"
        summary = "Some modifiable or baseline risk factors are present. Preventive lifestyle updates and periodic checkups are advisable."
    else:
        category = "LOW"
        summary = "Overall estimated risk score is low based on the provided inputs. Continue regular healthy habits and routine checkups."

    if not recommendations:
        recommendations.append("Maintain balanced nutrition, regular physical activity, quality sleep, and annual checkups.")

    return {
        "bmi": bmi,
        "risk_score": bounded_score,
        "risk_category": category,
        "risk_factors": factors,
        "explanation": summary,
        "recommendations": recommendations,
    }


class PredictionService:
    """Computes explainable risk assessments and stores them in Neon PostgreSQL."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def create_prediction(
        self,
        *,
        user_id: UUID,
        payload: HealthRiskPredictionRequest,
    ) -> HealthPrediction:
        result = compute_risk_assessment(payload)
        record = HealthPrediction(
            user_id=user_id,
            input_metrics={**payload.model_dump(), "bmi": result["bmi"]},
            risk_score=result["risk_score"],
            risk_category=result["risk_category"],
            risk_factors=result["risk_factors"],
            explanation=result["explanation"],
            recommendations=result["recommendations"],
            disclaimer=PREDICTION_DISCLAIMER,
        )
        self.db.add(record)
        await self.db.commit()
        await self.db.refresh(record)
        return record
