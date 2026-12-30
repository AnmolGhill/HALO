# HALO FastAPI Server (`server/`)

This directory contains the Python 3.12+ FastAPI backend for **HALO (Healthcare AI Linked Operations)**.

> **Database Policy:** Connects exclusively to **Neon PostgreSQL** using **async SQLAlchemy 2.x** (`create_async_engine`, `AsyncSession`, `async_sessionmaker`) and **`asyncpg`**. SQLite, `psycopg`, and `psycopg2` are completely removed — there is no local database file and no fallback.

## Architecture Layout

```text
server/
├── app/
│   ├── main.py                 # FastAPI factory, lifespan, CORS, health endpoints
│   ├── core/
│   │   ├── config.py           # Pydantic Settings v2 (validates PostgreSQL URLs only)
│   │   ├── exceptions.py       # Centralized leak-free exception handlers
│   │   ├── logging.py          # Structured JSON logging with secret/PII redaction
│   │   └── security.py         # Argon2id hashing, PyJWT, SHA-256 digests, CSRF
│   ├── db/
│   │   ├── base.py             # SQLAlchemy DeclarativeBase
│   │   └── session.py          # Async pooled asyncpg engine, AsyncSessionLocal, get_db()
│   ├── api/v1/
│   │   ├── api.py              # Central v1 router aggregator
│   │   └── endpoints/          # auth, users, dashboard, reports, medicines, predictions, medical_images, ai_assistant
│   ├── models/                 # SQLAlchemy ORM models (PostgreSQL tables)
│   ├── schemas/                # Pydantic v2 input/output validation schemas
│   ├── services/               # Business logic & Google Gemini AI integration
│   ├── repositories/           # Reusable PostgreSQL query classes
│   ├── middleware/             # Security headers, correlation IDs, SlowAPI rate limiter
│   ├── dependencies/           # get_db, get_current_user, require_roles, ensure_patient_access
│   ├── utils/                  # Validators & magic-byte file upload security
│   └── tests/                  # Pytest unit & optional PostgreSQL integration tests
├── alembic/                    # PostgreSQL migration environment & version scripts
├── alembic.ini                 # Alembic config (reads DATABASE_URL from .env)
├── requirements.txt            # Locked Python dependency ranges
├── .env.example                # Environment variable template
├── .dockerignore               # Server Docker ignore rules
└── Dockerfile                  # Production non-root container image
```

## Quick Start (Windows PowerShell)

```powershell
cd server
uv venv .venv --python 3.12
uv pip install --python .venv/Scripts/python.exe -r requirements.txt
copy .env.example .env
# Edit .env with your Neon DATABASE_URL, JWT_SECRET_KEY, and GEMINI_API_KEY

# Run migrations against Neon PostgreSQL
.\.venv\Scripts\alembic.exe upgrade head

# Start development server
.\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000
```

## Neon PostgreSQL & Alembic Commands

```powershell
.\.venv\Scripts\alembic.exe current
.\.venv\Scripts\alembic.exe history
.\.venv\Scripts\alembic.exe revision --autogenerate -m "description"
.\.venv\Scripts\alembic.exe upgrade head
```

## Testing

```powershell
.\.venv\Scripts\pytest.exe -v
```

For live PostgreSQL integration tests, set `TEST_DATABASE_URL` to a dedicated test database (never your production Neon database).
