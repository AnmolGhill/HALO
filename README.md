# HALO 🏥

[![Python](https://img.shields.io/badge/Python-3.12+-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-Neon_(asyncpg)-4169E1?logo=postgresql&logoColor=white)](https://neon.tech/)
[![SQLAlchemy](https://img.shields.io/badge/SQLAlchemy-2.x_Async-D71F00)](https://www.sqlalchemy.org/)
[![React](https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=black)](https://react.dev/)

**HALO (Healthcare AI Linked Operations)** is a full-stack healthcare AI platform powered by **Python FastAPI**, **Neon PostgreSQL (async SQLAlchemy 2.x + `asyncpg`)**, **React 19 + Vite 7**, and **Google Gemini AI**.

> ℹ️ **Database Policy:** HALO uses **Neon PostgreSQL** exclusively via asynchronous `asyncpg`. SQLite, `psycopg`, and `psycopg2` have been completely removed — there is no local database file and no fallback.

---

## 🌟 Features

### 🔐 Authentication & Security
- **Custom JWT Authentication** (PyJWT) replacing the legacy session-token backend
- **Argon2id Password Hashing** via `pwdlib[argon2]` with transparent legacy bcrypt verification & upgrade on login
- **Short-Lived Access Tokens** (default `15 min`, stored in React memory only)
- **Rotating HttpOnly Refresh Cookies** (default `7 days`, `SameSite=Lax`, `Secure` in production) stored as **SHA-256 hashes only** in Neon PostgreSQL
- **Token-Family Reuse Detection** — replaying an already-rotated refresh token revokes the entire session family
- **Double-Submit CSRF Protection** (`halo_csrf_token` cookie + `X-CSRF-Token` header)
- **Brute-Force Lockout** (5 failed attempts → 15 min lockout) & generic auth failure messages (no user enumeration)
- **Email OTP Verification, Password Reset & Password Change** with HMAC-SHA256 6-digit email OTPs (`email_service.py` SMTP), unverified login blocking (`403 EMAIL_NOT_VERIFIED`), single-use reset tokens, and full session revocation
- **Role-Based Access Control (RBAC)** for `PATIENT`, `DOCTOR`, and `ADMIN` with explicit doctor–patient consent (`doctor_patient_consents`)
- **Security Hardening**: CORS allowlist, SlowAPI rate limiting (Redis optional), hardened HTTP headers, redacted JSON logging, and immutable `audit_logs`

### 👤 Health Profiles & Dashboard
- Personal & medical profiles (height, weight, blood type, BP, heart rate, BMI, allergies, medications, conditions, emergency contact)
- Profile photo upload (base64 validated image formats, size-limited)
- Notification & privacy preferences persisted in PostgreSQL (`settings_json`)
- Activity timeline (`user_activities`) and aggregated dashboard metrics (`/api/v1/dashboard/summary`)
- Patient-controlled doctor consent grant/revoke endpoints

### 📄 Medical Report Analysis
- PDF and image report uploads with **magic-byte verification**, MIME checks, Pillow integrity checks, and randomized storage names
- Automatic PDF text extraction (`pypdf`, up to 25 pages)
- **Google Gemini AI** structured report parsing: summary, extracted parameters, abnormal findings, plain-language terminology explanations, lifestyle tips, and doctor consultation guidance
- Graceful `PENDING_AI` storage fallback when Gemini is temporarily unavailable

### 💊 Medicine Interaction & Packaging Recognition
- Multi-medicine interaction check backed by a **curated PostgreSQL clinical reference table** (`medicine_interaction_references`, 10 FDA-documented seed pairs)
- Strict anti-hallucination policy: never fabricates unverified drug interactions
- Severity classification (`NONE_KNOWN`, `MINOR`, `MODERATE`, `MAJOR`, `CONTRAINDICATED`) and per-user check history
- Gemini Vision medicine packaging photo reader (`/api/v1/medicines/analyze-image`) wired directly into `Medicine.jsx`

### 📊 Health Risk Prediction
- Deterministic, explainable risk scoring based on age, BMI, blood pressure, fasting glucose, smoking status, weekly physical activity, and family history
- Clear categorization (`LOW`, `MODERATE`, `HIGH`), per-factor point breakdown, recommendations, and explicit non-diagnostic disclaimer
- Full per-user prediction history persisted in Neon PostgreSQL

### 🖼️ Medical Image Classification
- Validated image upload (`JPEG`, `PNG`, `WebP`, `GIF`) with size limits and Pillow decoding checks
- **Gemini Vision** preliminary triage returning label, bounded confidence score (`0.0–1.0`), observations, differential considerations, and next steps
- Persisted per user inside `medical_image_records`

### 🤖 AI Healthcare Assistant & Symptom Checker
- Multi-language support (**English**, **Hindi**, **Punjabi**, **Odia**)
- Safety-first system prompts highlighting emergency warning signs first (no diagnosis claims, no drug prescribing)
- XSS-safe HTML rendering via `DOMPurify` in React
- Persistent user-isolated multi-turn conversations (`ai_conversations` & `ai_messages`)

---

## 🏗️ Architecture

```text
HALO/
├── .vscode/                                   # VS Code workspace settings
├── client/                                    # React 19 + Vite 7 frontend
│   ├── public/                                # Static assets, icons & manifest
│   ├── src/
│   │   ├── components/                        # Navbar, Sidebar, ProtectedRoute, BackendStatus, ConnectionTest, GoogleMapWidget
│   │   ├── contexts/
│   │   │   ├── AuthContext.jsx                # JWT session hydration, login/register/logout state
│   │   │   └── LanguageContext.jsx            # Multi-language translations (en, hi, pa, or)
│   │   ├── pages/
│   │   │   ├── Home.jsx                       # Health overview dashboard & map widget
│   │   │   ├── Health.jsx                     # Health profile form
│   │   │   ├── Profile.jsx                    # Personal/health/activity/settings tabs & photo upload
│   │   │   ├── Chatbot.jsx                    # Multi-language AI symptom checker (DOMPurify)
│   │   │   ├── Medicine.jsx                   # Medicine image analyzer (live API)
│   │   │   ├── Doctor.jsx                     # Doctor directory UI
│   │   │   ├── EQTest.jsx                     # Emotional intelligence self-assessment
│   │   │   ├── Login.jsx                      # Sign-in page
│   │   │   ├── Register.jsx                   # Registration page
│   │   │   └── About.jsx                      # Platform overview
│   │   ├── services/
│   │   │   └── api.js                         # Centralized Axios client (in-memory JWT, single-flight refresh, CSRF)
│   │   └── styles/                            # Application stylesheets
│   ├── .env.example
│   ├── package.json
│   └── vite.config.js                         # Proxies /api -> http://127.0.0.1:8000
├── server/                                    # Python 3.12+ FastAPI + Neon PostgreSQL (asyncpg)
│   ├── alembic/
│   │   ├── versions/                          # Native PostgreSQL migration history
│   │   ├── env.py                             # Async Alembic environment (NullPool + TLS)
│   │   └── script.py.mako
│   ├── app/
│   │   ├── main.py                            # App factory, lifespan, CORS, health probes, `python -m app.main`
│   │   ├── core/
│   │   │   ├── config.py                      # Pydantic Settings v2 (HOST, PORT, asyncpg URL normalization)
│   │   │   ├── security.py                    # Argon2id, legacy bcrypt upgrade, PyJWT, SHA-256, CSRF
│   │   │   ├── exceptions.py                  # Centralized leak-free exception handlers
│   │   │   └── logging.py                     # Structured JSON logging with secret/PII redaction
│   │   ├── db/
│   │   │   ├── base.py                        # SQLAlchemy 2.x DeclarativeBase
│   │   │   └── session.py                     # create_async_engine, AsyncSessionLocal, get_db(), health check
│   │   ├── api/v1/
│   │   │   ├── api.py                         # Central /api/v1 router aggregator
│   │   │   └── endpoints/                     # auth, users, dashboard, reports, medicines, predictions, medical_images, ai_assistant
│   │   ├── models/                            # SQLAlchemy ORM models (PostgreSQL tables)
│   │   ├── schemas/                           # Pydantic v2 request/response schemas
│   │   ├── services/                          # Auth, Email (SMTP OTP), User, Gemini, Report, Medicine, Prediction, AI Assistant
│   │   ├── repositories/                      # Async SQLAlchemy data-access layer
│   │   ├── dependencies/                      # get_db, get_current_user, require_roles, ensure_patient_access
│   │   ├── middleware/                        # SecurityHeadersMiddleware, X-Request-ID, SlowAPI limiter
│   │   ├── utils/                             # Validators & magic-byte upload handler
│   │   └── tests/                             # Offline unit tests + optional live asyncpg integration test
│   ├── .dockerignore
│   ├── .env.example
│   ├── .gitignore
│   ├── alembic.ini
│   ├── Dockerfile                             # Non-root production container image
│   ├── pytest.ini
│   ├── requirements.txt
│   └── README.md
├── output/                                    # Generated project outputs
├── .dockerignore
├── .gitignore
├── docker-compose.yml                         # Runs FastAPI server directly against Neon PostgreSQL
├── HALO_Project_Documentation.pdf             # Onboarding PDF reference
└── README.md
```

---

## 🗄️ Database Schema (Neon PostgreSQL)

HALO uses **Neon PostgreSQL only** (no SQLite, no local database files). All tables use UUID primary keys, timestamps, indexes, and foreign keys managed via Alembic:

| Table | Purpose |
|---|---|
| `users` | Accounts, Argon2id `password_hash`, `role` (`PATIENT`/`DOCTOR`/`ADMIN`), lockout counters, `settings_json` |
| `patient_health_profiles` | 1:1 vitals, height, weight, blood type, BP, heart rate, BMI, allergies, medications, conditions, emergency contact |
| `user_activities` | 1:N user activity timeline entries |
| `doctor_patient_consents` | Explicit opt-in consent records allowing a `DOCTOR` to read a specific `PATIENT`'s records |
| `refresh_token_sessions` | SHA-256 hashed refresh tokens, `jti`, `token_family_id`, rotation link, revocation & expiry |
| `password_reset_tokens` | Single-use, time-limited SHA-256 hashed password reset tokens |
| `email_verification_tokens` | Single-use, time-limited SHA-256 hashed email verification tokens |
| `audit_logs` | Security & sensitive medical record access audit trail (no raw secrets/PII) |
| `medical_reports` | Uploaded PDF/image report metadata, checksum, extracted text, processing status |
| `medical_report_analyses` | Structured Gemini report analysis (summary, parameters, abnormal findings, terminology, recommendations) |
| `medical_image_records` | Medical image classification metadata, predicted label, confidence score, observations |
| `health_predictions` | Explainable health risk scoring history, factor breakdowns, recommendations |
| `medicine_interaction_references` | Curated FDA-documented drug-drug interaction reference pairs (`drug_a < drug_b`) |
| `medicine_check_records` | Per-user medicine interaction check history |
| `ai_conversations` | User-specific AI healthcare assistant threads and language setting |
| `ai_messages` | Ordered `user` and `assistant` message turns within each conversation |
| `alembic_version` | Alembic schema migration tracking table |

---

## 🔐 Authentication Flow

1. **Register** (`POST /api/v1/auth/register`) → validates strong password, hashes with Argon2id, saves user (`is_email_verified=false`) + empty health profile, stores HMAC-SHA256 6-digit OTP, emails it via SMTP, and returns `requires_verification: true` (**no auto-login**).
2. **Verify Email OTP** (`POST /api/v1/auth/verify-otp`) → validates the 6-digit OTP, marks `is_email_verified=true`, and issues access JWT + HttpOnly refresh cookie + CSRF cookie. (`POST /api/v1/auth/resend-otp` sends a fresh code.)
3. **Login** (`POST /api/v1/auth/login`) → checks brute-force lockout, verifies Argon2id (or upgrades legacy bcrypt), blocks unverified accounts (`403 EMAIL_NOT_VERIFIED`), and issues access JWT + HttpOnly refresh cookie + CSRF cookie.
4. **Protected Requests** → React sends `Authorization: Bearer <access_token>` from memory.
5. **Silent Refresh** (`POST /api/v1/auth/refresh`) → validates `X-CSRF-Token` header against `halo_csrf_token` cookie, rotates refresh token in PostgreSQL, and revokes the old one. Replaying a revoked token revokes the entire session family; invalid/missing refresh clears stale cookies automatically.
6. **Logout** (`POST /api/v1/auth/logout`) → revokes session family in Neon PostgreSQL and clears cookies.
7. **Password Reset / Change** → invalidates single-use reset token and revokes all active refresh sessions.

---

## 🚀 Getting Started

### Prerequisites
- **Python 3.12+** (or [`uv`](https://docs.astral.sh/uv/))
- **Node.js 18+** & npm
- A **Neon PostgreSQL** project (free tier works: [neon.tech](https://neon.tech))
- *(Optional for AI endpoints)* Google **Gemini API Key**

### Installation (Windows PowerShell)

1. **Navigate to the project root**
   ```powershell
   cd HALO
   ```

2. **Configure and install the server (`server/`)**
   ```powershell
   cd server
   uv venv .venv --python 3.12
   uv pip install --python .venv/Scripts/python.exe -r requirements.txt
   copy .env.example .env
   ```

   Edit `server/.env` with your Neon PostgreSQL URL and strong secrets:
   ```env
   ENVIRONMENT=development
   HOST=0.0.0.0
   PORT=8000
   DEBUG=true
   CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173

   # Neon PostgreSQL (required — postgresql:// is auto-normalized to postgresql+asyncpg://)
   DATABASE_URL=postgresql+asyncpg://USER:PASSWORD@ep-xxxx-pooler.REGION.aws.neon.tech/HALO?sslmode=require
   DIRECT_DATABASE_URL=postgresql+asyncpg://USER:PASSWORD@ep-xxxx.REGION.aws.neon.tech/HALO?sslmode=require

   # Generate with: python -c "import secrets; print(secrets.token_urlsafe(48))"
   JWT_SECRET_KEY=your-long-random-secret

   # Google Gemini AI (server-side only)
   GEMINI_API_KEY=your-gemini-api-key
   GEMINI_MODEL=gemini-2.5-flash
   ```

3. **Apply Alembic migrations to Neon PostgreSQL**
   ```powershell
   .\.venv\Scripts\python.exe -m alembic upgrade head
   ```

4. **Configure and install the frontend (`client/`)**
   ```powershell
   cd ..\client
   copy .env.example .env
   npm ci --legacy-peer-deps
   ```

### Running the Application

1. **Start the FastAPI server** (from `HALO/server/` — reads `HOST`, `PORT`, and `DEBUG` from `server/.env` automatically):
   ```powershell
   cd HALO\server
   .\.venv\Scripts\python.exe -m app.main
   ```
   *(If your venv is already activated: `python -m app.main`)*

2. **Start the React + Vite frontend** (from `HALO/client/`):
   ```powershell
   cd HALO\client
   npm run dev
   ```

3. **Access the application**
   - **Frontend**: `http://localhost:5173`
   - **Backend API**: `http://localhost:8000`
   - **Health Check**: `http://localhost:8000/api/v1/health`
   - **Liveness / Readiness**: `http://localhost:8000/healthz` · `http://localhost:8000/readyz`
   - **Swagger UI Docs**: `http://localhost:8000/docs`
   - **ReDoc**: `http://localhost:8000/redoc`

---

## 🐳 Docker Deployment

`HALO` ships with [server/Dockerfile](server/Dockerfile), [docker-compose.yml](docker-compose.yml), and root + server `.dockerignore` files excluding `.env`, `.venv`, tests, docs, uploads, and caches.

```powershell
cd HALO
copy server\.env.example server\.env   # Fill in Neon DATABASE_URL & secrets
docker compose up --build
```

The container automatically executes `alembic upgrade head` before starting Uvicorn on port `8000`. No local database container is created — it connects straight to Neon PostgreSQL.

---

## 📡 API Endpoints Overview

### Health
- `GET /healthz` · `GET /readyz` · `GET /api/health` · `GET /api/v1/health`

### Authentication (`/api/v1/auth`)
- `POST /register` · `POST /verify-otp` · `POST /resend-otp` · `POST /login` · `POST /refresh` · `POST /logout`
- `POST /verify-email` · `POST /forgot-password` · `POST /reset-password` · `POST /change-password`
- `GET /me` · `GET /verify` · `GET /sessions`

### Users, Profiles, Consents & Admin (`/api/v1/users`)
- `GET /me/profile` · `GET /{user_id}/profile`
- `PUT /{user_id}/profile` · `PUT /{user_id}/health` · `PUT /{user_id}/settings` · `PUT /{user_id}/activity`
- `POST /me/consents` · `DELETE /me/consents/{doctor_id}`
- `GET /` *(ADMIN)* · `PATCH /{user_id}/role` *(ADMIN)*

### Dashboard (`/api/v1/dashboard`)
- `GET /summary`

### Medical Reports (`/api/v1/reports`)
- `POST /analyze` · `GET /` · `GET /{report_id}` · `DELETE /{report_id}`

### Medicines (`/api/v1/medicines`)
- `POST /interactions` · `GET /interactions/history` · `POST /analyze-image`

### Health Risk Predictions (`/api/v1/predictions`)
- `POST /health-risk` · `GET /health-risk/history`

### Medical Images (`/api/v1/medical-images`)
- `POST /classify` · `GET /`

### AI Healthcare Assistant (`/api/v1/ai`)
- `POST /diagnosis`
- `POST /conversations` · `GET /conversations` · `GET /conversations/{conversation_id}` · `POST /conversations/{conversation_id}/messages`

---

## 🔧 Technology Stack

- **Backend**: Python 3.12+, FastAPI, Uvicorn, Pydantic v2, `pydantic-settings`, `email-validator`
- **Database**: Neon PostgreSQL, SQLAlchemy 2.x (async), **`asyncpg`**, Alembic (async)
- **Security**: PyJWT, `pwdlib[argon2]`, double-submit CSRF, SlowAPI (Redis optional)
- **AI & Media**: `google-genai` SDK, `pypdf`, Pillow
- **Frontend**: React 19, Vite 7, React Router 7, Axios, DOMPurify, FontAwesome
- **Testing & DevOps**: Pytest, `pytest-asyncio`, HTTPX, Docker, Docker Compose

---

## 🧪 Running Tests & Migrations

```powershell
# Alembic (from HALO/server/)
.\.venv\Scripts\python.exe -m alembic current
.\.venv\Scripts\python.exe -m alembic history
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m alembic revision --autogenerate -m "describe change"

# Offline unit tests (no SQLite, zero DB required)
.\.venv\Scripts\python.exe -m pytest -v

# Optional live asyncpg PostgreSQL test (use a dedicated test DB/branch)
$env:TEST_DATABASE_URL="postgresql+asyncpg://USER:PASSWORD@HOST/TEST_DB?sslmode=require"
.\.venv\Scripts\python.exe -m pytest -v

# Frontend production build (from HALO/client/)
npm run build
```

---

## 🔒 Security Features

- Argon2id password hashing via `pwdlib[argon2]`
- Signed JWT access tokens validating signature, expiry, `iss`, `aud`, `jti`, and `type`
- SHA-256 hashed refresh tokens with rotation, reuse detection, and family revocation
- Double-submit CSRF protection on cookie-authenticated refresh/logout endpoints
- Strict RBAC (`PATIENT`, `DOCTOR`, `ADMIN`) plus explicit doctor–patient consent
- Rate limiting via SlowAPI (Redis-backed when `REDIS_URL` is configured)
- Magic-byte file upload validation, size limits, Pillow integrity checks, and UUID storage names
- Secure HTTP headers, redacted JSON logging, and immutable `audit_logs`
- Environment-based secrets only — `.env`, keys, caches, and DB artifacts excluded via `.gitignore` and `.dockerignore`

---

## 📚 Feature Documentation

Explore detailed workflow guides (with Mermaid diagrams, API contracts, database tables, and key source files) for every HALO module:

| Module | Guide |
|---|---|
| 🔐 Authentication, JWT, CSRF, Consent & RBAC | [AUTH_SECURITY_WORKFLOW.md](AUTH_SECURITY_WORKFLOW.md) |
| 👤 Health Profiles, Consent & Dashboard | [HEALTH_PROFILE_DASHBOARD_WORKFLOW.md](HEALTH_PROFILE_DASHBOARD_WORKFLOW.md) |
| 📄 Medical Report Analysis (PDF/Image + Gemini) | [MEDICAL_REPORT_ANALYSIS_WORKFLOW.md](MEDICAL_REPORT_ANALYSIS_WORKFLOW.md) |
| 💊 Medicine Interaction & Image Recognition | [MEDICINE_INTERACTION_RECOGNITION_WORKFLOW.md](MEDICINE_INTERACTION_RECOGNITION_WORKFLOW.md) |
| 📊 Explainable Health Risk Prediction | [HEALTH_RISK_PREDICTION_WORKFLOW.md](HEALTH_RISK_PREDICTION_WORKFLOW.md) |
| 🖼️ Medical Image Classification (Gemini Vision) | [MEDICAL_IMAGE_CLASSIFICATION_WORKFLOW.md](MEDICAL_IMAGE_CLASSIFICATION_WORKFLOW.md) |
| 🤖 AI Healthcare Assistant & Multi-Language Chat | [AI_CHATBOT_ASSISTANT_WORKFLOW.md](AI_CHATBOT_ASSISTANT_WORKFLOW.md) |
| 🗄️ Neon PostgreSQL, Asyncpg, Alembic & Deployment | [DATABASE_AND_DEPLOYMENT_GUIDE.md](DATABASE_AND_DEPLOYMENT_GUIDE.md) |
| 📄 Onboarding PDF Reference | [HALO_Project_Documentation.pdf](HALO_Project_Documentation.pdf) |

---

## 🔄 Version History

- **v2.0.0** — Complete backend modernization
  - Migrated backend to Python 3.12+ FastAPI in `HALO/server/`
  - Removed SQLite and `psycopg`/`psycopg2`; standardized on **Neon PostgreSQL + async SQLAlchemy 2.x + `asyncpg` + async Alembic**
  - Implemented Argon2id, JWT, rotated HttpOnly refresh cookies, reuse detection, CSRF double-submit, lockout, email verification, password reset, and consent-based RBAC
  - Added medical report analysis, medicine interaction reference checker, health risk prediction, medical image triage, and persistent multi-language AI chat
  - Added `python -m app.main` runner reading `HOST`, `PORT`, and `DEBUG` from `server/.env`
  - Hardened `.gitignore`, `.dockerignore`, `Dockerfile`, and `docker-compose.yml`

---

**HALO** — Linking intelligent healthcare operations with secure, scalable AI engineering.
