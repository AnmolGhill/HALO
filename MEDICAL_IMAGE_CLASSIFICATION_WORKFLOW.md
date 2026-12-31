# 🖼️ Medical Image Classification Workflow — HALO

[![Vision](https://img.shields.io/badge/Model-Gemini_Vision_(google--genai)-009688)](https://ai.google.dev/)
[![Security](https://img.shields.io/badge/Upload-Magic_Bytes_%2B_Pillow-4169E1)](#-validation--storage)
[![Database](https://img.shields.io/badge/Store-Neon_PostgreSQL_(asyncpg)-4169E1)](https://neon.tech/)

Handles secure upload, integrity verification, and **Gemini Vision** preliminary triage classification for medical images in **HALO v2.0.0**.

> ⚠️ Because no custom cleared radiology/dermatology ML model weights exist in this repository, HALO uses Gemini Vision with explicit non-diagnostic disclaimers and bounded confidence indicators.

---

## 📑 Table of Contents
- [🔄 Classification Pipeline Diagram](#-classification-pipeline-diagram)
- [🛡️ Validation & Storage](#️-validation--storage)
- [📡 API Endpoints](#-api-endpoints)
- [🗄️ Database Tables Used](#️-database-tables-used)
- [🧩 Key Source Files](#-key-source-files)

---

## 🔄 Classification Pipeline Diagram

```mermaid
flowchart TD
    U["User Uploads Image + optional category_hint"] --> VAL["Size + Magic Bytes + Pillow Verify"]
    VAL --> SAVE["Save Under UUID Name (UPLOAD_DIR/medical_images/)"]
    SAVE --> GEM["Gemini Vision Multimodal Request"]
    GEM --> PARSE["Parse JSON + Clamp confidence_score (0.0–1.0)"]
    PARSE --> DB[("Insert medical_image_records (Neon)")]
    DB --> RES["201 Created: Label + Confidence + Observations + Disclaimer"]
```

---

## 🛡️ Validation & Storage

- Allowed image formats verified by **magic bytes**: `image/jpeg`, `image/png`, `image/webp`, `image/gif`.
- Maximum size enforced via `MAX_UPLOAD_SIZE_MB` (default `10 MB`).
- Decoded via Pillow (`Image.verify()`) to record actual `(width, height)` dimensions and reject corrupted files.
- Stored with randomized UUID filenames outside any public web root.

---

## 📡 API Endpoints

| Method | Endpoint | Auth | Description |
|---|---|---|---|
| `POST` | `/api/v1/medical-images/classify` | Bearer JWT (AI rate-limited) | Upload image (`file`, optional `category_hint`) & classify via Gemini Vision |
| `GET` | `/api/v1/medical-images` | Bearer JWT | List current user's medical image classification records |

---

## 🗄️ Database Tables Used

- `medical_image_records` — `id`, `user_id`, `original_filename`, `stored_filename`, `mime_type`, `file_size_bytes`, `category_hint`, `predicted_label`, `confidence_score`, `classification_details` (JSON: dimensions, observations, differential_considerations, recommended_next_steps), `disclaimer`, `model_used`

---

## 🧩 Key Source Files

**Backend (`HALO/server/`)**
- `app/utils/file_handler.py` — upload validation & safe disk storage
- `app/services/report_service.py` — `validate_image_integrity()`, `classify_medical_image()`
- `app/services/gemini_service.py` — `generate_with_media()`
- `app/api/v1/endpoints/medical_images.py`

**Frontend (`HALO/client/`)**
- `src/services/api.js` — `apiService.medicalImages.{list, classify}`

---

⬅️ Previous: [HEALTH_RISK_PREDICTION_WORKFLOW.md](HEALTH_RISK_PREDICTION_WORKFLOW.md) · Next: [AI_CHATBOT_ASSISTANT_WORKFLOW.md](AI_CHATBOT_ASSISTANT_WORKFLOW.md)
