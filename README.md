# HALO — Healthcare AI Linked Operations

HALO is a full-stack healthcare AI platform built with a **React + Vite** frontend (`client/`), a **FastAPI** Python backend (`server/`), and **Neon PostgreSQL** as the **sole** database.

> **Database Policy:** HALO uses **Neon PostgreSQL** exclusively (via async SQLAlchemy 2.x + **`asyncpg`**). SQLite, `psycopg`, and `psycopg2` are **not** used or supported anywhere in this project, and there is no fallback to any local file database.

---

## Table of Contents

1. [Project Overview](#1-project-overview)
2. [Directory Structure](#2-directory-structure)
3. [Server (FastAPI) Architecture](#3-server-fastapi-architecture)
4. [Frontend (React) Architecture](#4-frontend-react-architecture)
5. [Technology Stack](#5-technology-stack)
6. [Neon PostgreSQL Setup](#6-neon-postgresql-setup)
7. [Environment Variable Configuration](#7-environment-variable-configuration)
8. [SQLAlchemy & Alembic Workflow](#8-sqlalchemy--alembic-workflow)
9. [Local Development Setup (Windows PowerShell)](#9-local-development-setup-windows-powershell)
10. [Docker Setup](#10-docker-setup)
11. [Testing](#11-testing)
12. [Production Deployment](#12-production-deployment)
13. [PDF Project Documentation](#13-pdf-project-documentation)

---

## 1. Project Overview

HALO provides:
- Secure authentication (Argon2id password hashing, short-lived JWT access tokens, HttpOnly rotated refresh cookies, CSRF protection, brute-force lockout, email verification, password reset).
- Role-based access control (`PATIENT`, `DOCTOR`, `ADMIN`) with explicit doctor–patient consent records.
- Patient health profiles, settings, activity timelines, and dashboard metrics.
- Medical report upload (PDF/image) with magic-byte validation and Gemini AI structured analysis.
- Medicine interaction checking backed by a curated PostgreSQL reference table (no fabricated interactions) and medicine packaging image analysis.
- Explainable health risk scoring (BMI, blood pressure, fasting glucose, smoking, activity, family history).
- Medical image preliminary triage via Gemini Vision.
- Multi-language AI healthcare assistant (`en`, `hi`, `pa`, `or`) with persistent conversation history.

---

## 2. Directory Structure

```text
xHALO/
├── .vscode/                    # VS Code workspace settings
├── server/                     # Python 3.12+ FastAPI backend
│   ├── app/
│   │   ├── main.py             # FastAPI app entrypoint, lifespan, CORS, health checks
│   │   ├── core/               # Settings, JWT/Argon2 security, exceptions, JSON logging
│   │   ├── db/                 # Async PostgreSQL engine (asyncpg), AsyncSessionLocal, Base
│   │   ├── api/v1/             # Versioned API router and route endpoints
│   │   ├── models/             # SQLAlchemy 2.x ORM models (PostgreSQL tables)
│   │   ├── schemas/            # Pydantic v2 request/response schemas
│   │   ├── services/           # Business logic & Google Gemini AI integration
│   │   ├── repositories/       # SQLAlchemy query layer (data access)
│   │   ├── middleware/         # Security headers, request IDs, rate limiting
│   │   ├── dependencies/       # Reusable FastAPI Depends() helpers (DB, auth, RBAC)
│   │   ├── utils/              # Password/phone validators & safe file upload handling
│   │   └── tests/              # Pytest unit and optional PostgreSQL integration tests
│   ├── alembic/                # PostgreSQL migration environment & version history
│   ├── alembic.ini             # Alembic config (URL injected dynamically from .env)
│   ├── requirements.txt        # Python dependencies (sqlalchemy[asyncio] + asyncpg)
│   ├── .env.example            # Safe template for server environment variables
│   ├── Dockerfile              # Non-root production container image
│   └── README.md               # Server-specific developer guide
├── client/                     # React 19 + Vite 7 frontend
├── output/                     # Generated project outputs
├── HALO_Project_Documentation.pdf  # Complete beginner-friendly PDF guide
├── .gitignore                  # Ignores secrets, venvs, node_modules, caches, DB files
├── .dockerignore               # Keeps Docker images lean and secret-free
├── docker-compose.yml          # Runs FastAPI server connected directly to Neon
└── README.md                   # This file
```

---

## 3. Server (FastAPI) Architecture

Every HTTP request flows through clean, single-responsibility layers:

```text
React Client
  → Middleware (CORS, Security Headers, X-Request-ID, SlowAPI Rate Limiting)
  → API Route (app/api/v1/endpoints/*)      # Parses HTTP input & returns JSON
  → Dependencies (app/dependencies/*)       # Injects AsyncSession & verifies JWT
  → Service (app/services/*)                # Business rules & Gemini AI calls
  → Repository (app/repositories/*)         # Async SQLAlchemy ORM queries
  → Neon PostgreSQL (via asyncpg over TLS)
```

---

## 4. Frontend (React) Architecture

- Located in `client/`.
- Centralized Axios client: `client/src/services/api.js` (targets `/api/v1`, sends `withCredentials: true`, attaches `X-CSRF-Token` on refresh/logout, holds access token **only in memory**, and queues concurrent 401 refreshes).
- `client/vite.config.js` proxies `/api` requests to `http://127.0.0.1:8000` during local development.
- Authentication state managed in `client/src/contexts/AuthContext.jsx`.

---

## 5. Technology Stack

| Layer | Technologies |
|-------|-------------|
| Backend | Python 3.12+, FastAPI, Uvicorn |
| Database | **Neon PostgreSQL** (cloud PostgreSQL — no SQLite, no psycopg) |
| ORM & Migrations | SQLAlchemy 2.x (`create_async_engine`, `AsyncSession`, `async_sessionmaker`), **`asyncpg`**, Alembic (async) |
| Validation & Config | Pydantic v2, `pydantic-settings`, `email-validator` |
| Auth & Security | PyJWT, `pwdlib` (Argon2id), HttpOnly cookies, CSRF double-submit, SlowAPI |
| AI & Media | `google-genai` SDK, `pypdf`, Pillow |
| Frontend | React 19, Vite 7, React Router 7, Axios, DOMPurify |
| Deployment | Docker, Docker Compose, Uvicorn |

---

## 6. Neon PostgreSQL Setup

1. Create a free project at https://console.neon.tech.
2. Copy the **pooled** connection string (recommended for FastAPI runtime) or **direct** connection string.
3. Convert the prefix to `postgresql+asyncpg://` (HALO also normalizes `postgresql://` automatically, strips libpq `sslmode`/`channel_binding`, and enables TLS via `ssl.SSLContext`):
   ```env
   DATABASE_URL=postgresql+asyncpg://USER:PASSWORD@ep-xxxx-pooler.region.aws.neon.tech/DATABASE?sslmode=require
   ```
4. Optionally set `DIRECT_DATABASE_URL` to your non-pooled Neon endpoint for running Alembic migrations cleanly.

> **Why `statement_cache_size=0`?** When a URL contains `-pooler.`, `server/app/db/session.py` automatically disables `asyncpg`'s prepared statement cache so Neon's PgBouncer transaction pooler never raises `DuplicatePreparedStatementError`.

---

## 7. Environment Variable Configuration

Copy `server/.env.example` to `server/.env` and configure:

- `DATABASE_URL` *(required)* — Neon PostgreSQL URL.
- `DIRECT_DATABASE_URL` *(optional)* — Direct Neon URL for Alembic DDL migrations.
- `JWT_SECRET_KEY` *(required in production)* — Generate with:
  ```powershell
  python -c "import secrets; print(secrets.token_urlsafe(48))"
  ```
- `GEMINI_API_KEY` — Google Gemini API key (server-side only; never commit or put in `client/`).
- `CORS_ORIGINS` — Comma-separated allowed frontend origins (e.g., `http://localhost:5173`).
- `COOKIE_SECURE` — `false` for local HTTP, **`true` in production (HTTPS)**.
- `REDIS_URL` *(optional)* — Shared rate-limit store for multi-instance deployments.

For the frontend, copy `client/.env.example` to `client/.env`:
```env
VITE_API_BASE_URL=/api/v1
VITE_GOOGLE_MAPS_API_KEY=your_key_here
```

---

## 8. SQLAlchemy & Alembic Workflow

All database schema changes are tracked through **Alembic** in `server/alembic/`. Run from `server/`:

```powershell
# Generate a new migration after editing models in app/models/
.\.venv\Scripts\alembic.exe revision --autogenerate -m "describe change"

# Apply all pending migrations to Neon PostgreSQL
.\.venv\Scripts\alembic.exe upgrade head

# Check current applied revision in Neon
.\.venv\Scripts\alembic.exe current

# View migration history
.\.venv\Scripts\alembic.exe history
```

---

## 9. Local Development Setup (Windows PowerShell)

### Start the FastAPI Server (`server/`)
```powershell
cd server
uv venv .venv --python 3.12
uv pip install --python .venv/Scripts/python.exe -r requirements.txt
copy .env.example .env
# Edit server/.env with your Neon DATABASE_URL, JWT_SECRET_KEY, and GEMINI_API_KEY

.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000
```

API docs (in development): `http://127.0.0.1:8000/docs`

### Start the React Frontend (`client/`)
Open a second PowerShell terminal at the repository root:
```powershell
cd client
npm ci --legacy-peer-deps
npm run dev
```

---

## 10. Docker Setup

No local database container is created — Docker connects directly to **Neon PostgreSQL** using `server/.env`.

```powershell
docker compose up --build
```

Or build the server image directly:
```powershell
docker build -t halo-server ./server
docker run -p 8000:8000 --env-file ./server/.env halo-server
```

---

## 11. Testing

```powershell
# Offline unit tests (config, PostgreSQL-only guard, Argon2, JWT, validators, risk scoring, OpenAPI)
cd server
.\.venv\Scripts\pytest.exe -v

# Optional live async PostgreSQL integration test (never wipes primary DATABASE_URL)
$env:TEST_DATABASE_URL="postgresql+asyncpg://USER:PASS@HOST/TEST_DB?sslmode=require"
.\.venv\Scripts\pytest.exe -v
```

Frontend production build check:
```powershell
cd client
npm run build
```

---

## 12. Production Deployment

1. Set `ENVIRONMENT=production`, `COOKIE_SECURE=true`, strong `JWT_SECRET_KEY`, and exact HTTPS `CORS_ORIGINS`.
2. Provide Neon `DATABASE_URL` (and optionally `DIRECT_DATABASE_URL`) via your platform's secret manager.
3. Set `GEMINI_API_KEY` and (for multi-replica deployments) `REDIS_URL`.
4. Deploy `server/Dockerfile`; container startup automatically executes `alembic upgrade head` before starting Uvicorn.
5. Configure health probes: `/healthz` (liveness) and `/readyz` (live Neon PostgreSQL readiness).

---

## 13. PDF Project Documentation

A beginner-friendly PDF guide covering the full architecture, request flow, database tables, auth flow, environment setup, and commands is available in the project root:

- [`HALO_Project_Documentation.pdf`](./HALO_Project_Documentation.pdf)
