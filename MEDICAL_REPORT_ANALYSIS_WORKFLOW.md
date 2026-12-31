# 📄 Medical Report Analysis Workflow — HALO

[![AI](https://img.shields.io/badge/AI-Google_Gemini_(google--genai)-009688)](https://ai.google.dev/)
[![Upload](https://img.shields.io/badge/Validation-Magic_Bytes_%2B_Pillow-4169E1)](#-upload-security-pipeline)
[![Database](https://img.shields.io/badge/Store-Neon_PostgreSQL_(asyncpg)-4169E1)](https://neon.tech/)

Secure PDF/image medical report upload, text extraction, structured **Google Gemini** analysis, abnormal value detection, terminology explanation, and per-user record isolation for **HALO v2.0.0**.

> ⚠️ AI-generated summaries are informational only and are **never** presented as a confirmed medical diagnosis or prescription.

---

## 📑 Table of Contents
- [✨ Core Features](#-core-features)
- [🛡️ Upload Security Pipeline](#️-upload-security-pipeline)
- [🔄 Processing Flow Diagram](#-processing-flow-diagram)
- [📡 API Endpoints](#-api-endpoints)
- [🗄️ Database Tables Used](#️-database-tables-used)
- [🧩 Key Source Files](#-key-source-files)

---

## ✨ Core Features

- 📤 Supports **PDF**, **JPEG**, **PNG**, **WebP**, and **GIF** medical reports (max `MAX_UPLOAD_SIZE_MB`, default `10 MB`).
- 📑 Extracts text from up to 25 PDF pages using `pypdf` (`max 30,000 chars`).
- 🤖 Uses Google Gemini (`google-genai` SDK, server-side only) to produce structured JSON:
  - Plain-language **summary**
  - Extracted **parameters** (`name`, `value`, `unit`, `reference_range`, `status`)
  - Highlighted **abnormal_findings** (`parameter`, `finding`, `severity`)
  - **terminology_explanations** (`term`, `explanation`)
  - Safe **lifestyle_recommendations**
  - **doctor_consultation_recommendation**
- 🛟 **Graceful Fallback (`PENDING_AI`)**: if Gemini is unconfigured or unreachable, the uploaded report is still safely persisted in Neon PostgreSQL so the user does not lose their upload.

---

## 🛡️ Upload Security Pipeline

1. **Empty & Size Guard**: rejects empty files (`400 EMPTY_FILE`) and oversized files (`413 FILE_TOO_LARGE`).
2. **Magic-Byte Inspection**: verifies actual file signatures (`%PDF-`, PNG, JPEG, GIF, WebP) instead of trusting browser MIME headers (`415 UNSUPPORTED_MEDIA_TYPE`).
3. **Image Integrity Check**: images are decoded via Pillow (`Image.verify()`) to block corrupted payloads (`400 CORRUPT_IMAGE`).
4. **Sanitized Names & Randomized Storage**: client filenames are stripped/sanitized; files are stored under UUID hex names inside `UPLOAD_DIR/reports/` with path-traversal protection and SHA-256 checksums.

---

## 🔄 Processing Flow Diagram

```mermaid
flowchart TD
    U["Patient Uploads PDF / Image"] --> VAL["file_handler.py: Size + Magic Bytes + SHA-256"]
    VAL -->|PDF| PDF["pypdf Text Extraction (<=25 pages)"]
    VAL -->|Image| IMG["Pillow Integrity Verification"]
    PDF --> SAVE["Store File (UUID name) + Insert medical_reports (PROCESSING)"]
    IMG --> SAVE
    SAVE --> GEM["GeminiService (server-side API key)"]
    GEM -->|Success| OK["Insert medical_report_analyses + status=ANALYZED"]
    GEM -->|Unavailable / Error| PEND["Insert fallback notice + status=PENDING_AI"]
    OK --> RES["201 Created: Report + Analysis + Disclaimer"]
    PEND --> RES
```

---

## 📡 API Endpoints

| Method | Endpoint | Auth | Description |
|---|---|---|---|
| `POST` | `/api/v1/reports/analyze` | Bearer JWT (AI rate-limited) | Upload PDF/image, extract text, analyze via Gemini |
| `GET` | `/api/v1/reports` | Bearer JWT | List current user's medical reports |
| `GET` | `/api/v1/reports/{report_id}` | Owner / Consented Doctor / Admin | Retrieve report & analysis (audit logged) |
| `DELETE` | `/api/v1/reports/{report_id}` | Owner / Admin | Delete DB record and stored upload file |

---

## 🗄️ Database Tables Used

- `medical_reports` — `id`, `user_id`, `original_filename`, `stored_filename`, `mime_type`, `file_size_bytes`, `sha256_checksum`, `extracted_text`, `status`
- `medical_report_analyses` — 1:1 `report_id`, `summary`, `parameters` (JSON), `abnormal_findings` (JSON), `terminology_explanations` (JSON), `lifestyle_recommendations` (JSON), `doctor_consultation_recommendation`, `disclaimer`, `model_used`
- `audit_logs` — `medical_report.read`

---

## 🧩 Key Source Files

**Backend (`HALO/server/`)**
- `app/utils/file_handler.py` — magic-byte detection, filename sanitization, safe disk storage & cleanup
- `app/services/gemini_service.py` — modern `google-genai` async wrapper & JSON fence parser
- `app/services/report_service.py` — PDF extraction, image check & structured Gemini prompt execution
- `app/models/medical_report.py` & `app/schemas/report.py`
- `app/api/v1/endpoints/reports.py`

**Frontend (`HALO/client/`)**
- `src/services/api.js` — `apiService.reports.{list, get, analyze, remove}`

---

⬅️ Previous: [HEALTH_PROFILE_DASHBOARD_WORKFLOW.md](HEALTH_PROFILE_DASHBOARD_WORKFLOW.md) · Next: [MEDICINE_INTERACTION_RECOGNITION_WORKFLOW.md](MEDICINE_INTERACTION_RECOGNITION_WORKFLOW.md)
