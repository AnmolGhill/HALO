# 📊 Health Risk Prediction Workflow — HALO

[![Scoring](https://img.shields.io/badge/Engine-Explainable_Rules-009688)](#-risk-scoring-factors)
[![Disclaimer](https://img.shields.io/badge/Clinical-Non--Diagnostic-F59E0B)](#-risk-categories)
[![Database](https://img.shields.io/badge/Store-Neon_PostgreSQL_(asyncpg)-4169E1)](https://neon.tech/)

Deterministic, transparent health risk estimation based on standard public-health thresholds, persisted per user in **Neon PostgreSQL**.

> ⚠️ Estimated wellness risk scores are **not** medical diagnoses. Every response includes an explicit non-diagnostic disclaimer and review recommendations.

---

## 📑 Table of Contents
- [🔄 Scoring Flow Diagram](#-scoring-flow-diagram)
- [📏 Risk Scoring Factors](#-risk-scoring-factors)
- [🏷️ Risk Categories](#️-risk-categories)
- [📡 API Endpoints](#-api-endpoints)
- [🗄️ Database Tables Used](#️-database-tables-used)
- [🧩 Key Source Files](#-key-source-files)

---

## 🔄 Scoring Flow Diagram

```mermaid
flowchart LR
    U["User Metrics JSON"] --> VAL["Pydantic Range Validation"]
    VAL --> CALC["compute_risk_assessment()"]
    CALC --> FAC["Per-Factor Points & Explanations"]
    FAC --> CAT["Category: LOW / MODERATE / HIGH"]
    CAT --> DB[("health_predictions (Neon)")]
    DB --> RES["201 Created + Disclaimer"]
```

---

## 📏 Risk Scoring Factors

Every input is validated by `HealthRiskPredictionRequest` (e.g., `age: 1–120`, `height_cm: 50–260`, `weight_kg: 10–400`, `systolic_bp: 60–260`):

| Factor | Thresholds | Max Points | Impact |
|---|---|---|---|
| **Age** | `>= 65` (+20), `>= 45` (+10) | 20 | Moderate / High |
| **BMI** | `>= 30` (+20), `>= 25` (+10), `< 18.5` (+8) | 20 | Moderate / High |
| **Blood Pressure** | `>= 140/90` (+22), `>= 130/80` (+12) | 22 | Moderate / High |
| **Fasting Glucose** | `>= 126 mg/dL` (+20), `>= 100 mg/dL` (+10) | 20 | Moderate / High |
| **Smoking Status** | Current smoker (+18) | 18 | High |
| **Physical Activity** | `< 75 min/week` (+10) | 10 | Moderate |
| **Family History** | Cardiovascular (+8), Diabetes (+6) | 14 | Moderate |

Total score is bounded to `0.0 – 100.0`.

---

## 🏷️ Risk Categories

| Score Range | Category | Guidance |
|---|---|---|
| `0.0 – 24.9` | `LOW` | Maintain healthy habits and annual checkups |
| `25.0 – 49.9` | `MODERATE` | Preventive lifestyle updates & periodic screening |
| `50.0 – 100.0` | `HIGH` | Schedule a preventive consultation with a clinician |

---

## 📡 API Endpoints

| Method | Endpoint | Auth | Description |
|---|---|---|---|
| `POST` | `/api/v1/predictions/health-risk` | Bearer JWT | Calculate, explain, and persist a risk estimate |
| `GET` | `/api/v1/predictions/health-risk/history` | Bearer JWT | List current user's historical risk predictions |

---

## 🗄️ Database Tables Used

- `health_predictions` — `id`, `user_id`, `input_metrics` (JSON incl. calculated `bmi`), `risk_score`, `risk_category`, `risk_factors` (JSON), `explanation`, `recommendations` (JSON), `disclaimer`, `created_at`

---

## 🧩 Key Source Files

**Backend (`HALO/server/`)**
- `app/schemas/prediction.py` — `HealthRiskPredictionRequest`, `HealthRiskPredictionResponse`
- `app/services/prediction_service.py` — `compute_risk_assessment()`, `PredictionService`
- `app/models/medical_report.py` — `HealthPrediction`
- `app/api/v1/endpoints/predictions.py`

**Frontend (`HALO/client/`)**
- `src/services/api.js` — `apiService.predictions.{predictHealthRisk, history}`

---

⬅️ Previous: [MEDICINE_INTERACTION_RECOGNITION_WORKFLOW.md](MEDICINE_INTERACTION_RECOGNITION_WORKFLOW.md) · Next: [MEDICAL_IMAGE_CLASSIFICATION_WORKFLOW.md](MEDICAL_IMAGE_CLASSIFICATION_WORKFLOW.md)
