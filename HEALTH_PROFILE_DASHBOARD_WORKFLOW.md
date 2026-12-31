# 👤 Health Profile, Consent & Dashboard Workflow — HALO

[![Profile](https://img.shields.io/badge/Module-Health_Profile-009688)](https://fastapi.tiangolo.com/)
[![Privacy](https://img.shields.io/badge/Access-Consent_RBAC-4169E1)](#️-doctorpatient-consent-model)
[![Database](https://img.shields.io/badge/Store-Neon_PostgreSQL_(asyncpg)-4169E1)](https://neon.tech/)

Manages personal details, structured medical profiles, notification/privacy preferences, activity timelines, doctor–patient access consent, and dashboard metrics for **HALO v2.0.0**.

---

## 📑 Table of Contents
- [✨ Capabilities](#-capabilities)
- [🔄 Data & Access Flow Diagram](#-data--access-flow-diagram)
- [🛡️ Doctor–Patient Consent Model](#️-doctorpatient-consent-model)
- [📡 API Endpoints](#-api-endpoints)
- [🗄️ Database Tables Used](#️-database-tables-used)
- [🧩 Key Source Files](#-key-source-files)

---

## ✨ Capabilities

- 🧾 **Complete Profile Retrieval** shaped to match the React UI (`profile`, `health`, `settings`, `activities`).
- 🩺 **Health Metrics**: height, weight, blood type, heart rate, blood pressure, BMI, DOB, gender, allergies, medications, conditions, and emergency contact details.
- 🖼️ **Profile Picture Upload**: validated base64 image data URL (`jpeg`, `png`, `webp`, `gif`, max 7 MB encoded).
- ⚙️ **Settings Persistence**: notification toggles (`healthReminders`, `appointmentAlerts`, `medicationReminders`) and privacy preferences (`profileVisibility`, `dataSharing`).
- 📅 **Activity Timeline**: chronological user events (up to 50 recent items returned).
- 📊 **Dashboard Summary**: live aggregate counts of reports, predictions, medicine checks, medical images, and AI conversations from Neon PostgreSQL.
- 🤝 **Strict Email Integrity**: email field on profile updates is ignored server-side so users cannot spoof another account's email.

---

## 🔄 Data & Access Flow Diagram

```mermaid
flowchart LR
    P["Patient (React)"] -->|"PUT /api/v1/users/{id}/health"| API["FastAPI Router"]
    D["Doctor (React)"] -->|"GET /api/v1/users/{id}/profile"| API
    API --> AUTH["ensure_patient_access()"]
    AUTH -->|"Owner or ADMIN"| SVC["UserService"]
    AUTH -->|"DOCTOR + active consent"| SVC
    AUTH -->|"No consent / Other patient"| DENY["403 FORBIDDEN"]
    SVC --> REPO["UserRepository"]
    REPO --> DB[("Neon PostgreSQL")]
```

---

## 🛡️ Doctor–Patient Consent Model

1. By default, **nobody** except the owning `PATIENT` (and `ADMIN` for administrative access) can read or modify a patient's profile.
2. A patient explicitly grants read access via `POST /api/v1/users/me/consents` with `{ "doctor_id": "<uuid>", "scope": "FULL_READ" }`.
3. A `DOCTOR` can **read** the patient's profile and medical reports while `is_active=true` and `revoked_at IS NULL`.
4. Doctors remain **blocked from writing/overwriting** patient profile fields.
5. Calling `DELETE /api/v1/users/me/consents/{doctor_id}` revokes access immediately and logs `consent.revoked` in `audit_logs`.

---

## 📡 API Endpoints

| Method | Endpoint | Auth | Description |
|---|---|---|---|
| `GET` | `/api/v1/dashboard/summary` | Bearer JWT | Profile + recent activities + PostgreSQL record counts |
| `GET` | `/api/v1/users/me/profile` | Bearer JWT | Fetch current user's complete profile |
| `GET` | `/api/v1/users/{user_id}/profile` | Owner / Consented Doctor / Admin | Fetch target patient's complete profile (audit logged) |
| `PUT` | `/api/v1/users/{user_id}/profile` | Owner / Admin | Update personal info & profile photo |
| `PUT` | `/api/v1/users/{user_id}/health` | Owner / Admin | Update vitals, conditions, allergies, medications |
| `PUT` | `/api/v1/users/{user_id}/settings` | Owner / Admin | Merge notification & privacy preferences |
| `PUT` | `/api/v1/users/{user_id}/activity` | Owner / Admin | Append activity timeline entry |
| `POST` | `/api/v1/users/me/consents` | Bearer JWT | Grant read consent to a `DOCTOR` |
| `DELETE` | `/api/v1/users/me/consents/{doctor_id}` | Bearer JWT | Revoke a doctor's active consent |
| `GET` | `/api/v1/users` | `ADMIN` only | List user accounts (paginated) |
| `PATCH` | `/api/v1/users/{user_id}/role` | `ADMIN` only | Update a user's RBAC role |

---

## 🗄️ Database Tables Used

- `users` — personal fields, `photo_url`, `settings_json`, `role`
- `patient_health_profiles` — 1:1 health measurements & emergency contact
- `user_activities` — activity history rows
- `doctor_patient_consents` — unique `(patient_id, doctor_id)` consent rows
- `audit_logs` — `patient_profile.read`, `consent.granted`, `consent.revoked`, `admin.role_updated`

---

## 🧩 Key Source Files

**Backend (`HALO/server/`)**
- `app/models/user.py` — `User`, `PatientHealthProfile`, `UserActivity`, `DoctorPatientConsent`
- `app/schemas/user.py` — strict Pydantic schemas (`extra="forbid"` blocks privilege-escalation payloads like `{"role": "ADMIN"}`)
- `app/services/user_service.py` — serialization & consent management logic
- `app/api/v1/endpoints/users.py` & `app/api/v1/endpoints/dashboard.py`

**Frontend (`HALO/client/`)**
- `src/pages/Home.jsx` — health overview & BMI display
- `src/pages/Health.jsx` — health profile editor
- `src/pages/Profile.jsx` — personal, health, activity, settings tabs & photo upload
- `src/services/api.js` — `apiService.profile.*` & `apiService.dashboard.getSummary()`

---

⬅️ Previous: [AUTH_SECURITY_WORKFLOW.md](AUTH_SECURITY_WORKFLOW.md) · Next: [MEDICAL_REPORT_ANALYSIS_WORKFLOW.md](MEDICAL_REPORT_ANALYSIS_WORKFLOW.md)
