# 💊 Medicine Interaction & Recognition Workflow — HALO

[![Safety](https://img.shields.io/badge/Safety-Zero_Fabrication-009688)](#-anti-hallucination-policy)
[![AI](https://img.shields.io/badge/Vision-Gemini_Packaging_Reader-4169E1)](#-medicine-image-recognition)
[![Database](https://img.shields.io/badge/Store-Neon_PostgreSQL_(asyncpg)-4169E1)](https://neon.tech/)

Combines a **verified PostgreSQL drug–drug interaction reference table** with **Google Gemini Vision** medicine packaging recognition for **HALO v2.0.0**.

---

## 📑 Table of Contents
- [🛡️ Anti-Hallucination Policy](#️-anti-hallucination-policy)
- [🔄 Interaction Check Flow Diagram](#-interaction-check-flow-diagram)
- [📋 Seeded Reference Interactions](#-seeded-reference-interactions)
- [📸 Medicine Image Recognition](#-medicine-image-recognition)
- [📡 API Endpoints](#-api-endpoints)
- [🗄️ Database Tables Used](#️-database-tables-used)
- [🧩 Key Source Files](#-key-source-files)

---

## 🛡️ Anti-Hallucination Policy

- Interaction checks query **only** the `medicine_interaction_references` table in Neon PostgreSQL — **never** free-form LLM guesses.
- Drug pairs are normalized (`lowercase`, collapsed whitespace) and sorted alphabetically (`drug_a < drug_b`) for deterministic lookups.
- When no documented interaction exists in the reference table, HALO explicitly returns `overall_severity: "NONE_KNOWN"` with the notice:
  > *"Absence of a match does NOT guarantee safety — always verify full prescriptions, dosages, and supplements with a pharmacist or physician."*

---

## 🔄 Interaction Check Flow Diagram

```mermaid
flowchart LR
    U["User Submits 2–20 Medicines"] --> NORM["Normalize & Deduplicate Names"]
    NORM --> PAIRS["Generate Alphabetical Pairs (a, b)"]
    PAIRS --> DB[("SELECT * FROM medicine_interaction_references")]
    DB --> RANK["Compute Highest Severity"]
    RANK --> SAVE["Persist in medicine_check_records"]
    SAVE --> RES["Return Findings + Unchecked Note + Disclaimer"]
```

---

## 📋 Seeded Reference Interactions

Idempotently seeded at startup (`seed_medicine_interactions()`):

| Drug A | Drug B | Severity | Clinical Risk |
|---|---|---|---|
| `aspirin` | `warfarin` | `MAJOR` | Additive bleeding risk |
| `ibuprofen` | `warfarin` | `MAJOR` | Bleeding risk & INR elevation |
| `aspirin` | `ibuprofen` | `MODERATE` | Reduced cardioprotection & GI irritation |
| `alcohol` | `metformin` | `MODERATE` | Lactic acidosis & glucose swings |
| `nitroglycerin` | `sildenafil` | `CONTRAINDICATED` | Severe, life-threatening hypotension |
| `ibuprofen` | `lisinopril` | `MODERATE` | Reduced BP control & kidney stress |
| `lisinopril` | `potassium` | `MODERATE` | Hyperkalemia risk |
| `fluoxetine` | `tramadol` | `MAJOR` | Serotonin syndrome & seizure risk |
| `amiodarone` | `simvastatin` | `MAJOR` | Myopathy / rhabdomyolysis risk |
| `clarithromycin` | `simvastatin` | `CONTRAINDICATED` | Severe muscle injury (rhabdomyolysis) |

> ⚠️ Expand `medicine_interaction_references` with a licensed clinical dataset (e.g., RxNorm / DrugBank) before clinical deployment.

---

## 📸 Medicine Image Recognition

- `client/src/pages/Medicine.jsx` uploads a clear packaging photo as `multipart/form-data` to `POST /api/v1/medicines/analyze-image` (replacing the old client-side mock timeout).
- Validates magic bytes, size, and Pillow integrity.
- Prompts Gemini Vision to return `name`, `genericName`, `manufacturer`, `uses`, `dosage` (`adults`, `children`, `maxDaily`), `sideEffects`, and `warnings` — explicitly instructing the model **not to guess** unreadable labels.

---

## 📡 API Endpoints

| Method | Endpoint | Auth | Description |
|---|---|---|---|
| `POST` | `/api/v1/medicines/interactions` | Bearer JWT | Check 2–20 medicines against verified reference table |
| `GET` | `/api/v1/medicines/interactions/history` | Bearer JWT | List current user's past interaction checks |
| `POST` | `/api/v1/medicines/analyze-image` | Bearer JWT (AI rate-limited) | Identify medication details from packaging photo |

---

## 🗄️ Database Tables Used

- `medicine_interaction_references` — unique `(drug_a, drug_b)`, `severity`, `summary`, `clinical_effect`, `recommendation`, `source`
- `medicine_check_records` — `user_id`, `medicines_queried` (JSON), `interactions_found` (JSON), `overall_severity`, `explanation`

---

## 🧩 Key Source Files

**Backend (`HALO/server/`)**
- `app/models/medicine.py` & `app/schemas/medicine.py`
- `app/services/medicine_service.py` — `SEED_INTERACTIONS`, `seed_medicine_interactions()`, `MedicineService`
- `app/api/v1/endpoints/medicines.py`

**Frontend (`HALO/client/`)**
- `src/pages/Medicine.jsx` — live photo upload & medicine analysis UI
- `src/services/api.js` — `apiService.medicines.{checkInteractions, history, analyzeImage}`

---

⬅️ Previous: [MEDICAL_REPORT_ANALYSIS_WORKFLOW.md](MEDICAL_REPORT_ANALYSIS_WORKFLOW.md) · Next: [HEALTH_RISK_PREDICTION_WORKFLOW.md](HEALTH_RISK_PREDICTION_WORKFLOW.md)
