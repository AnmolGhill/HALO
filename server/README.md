# HALO FastAPI Server (`HALO/server/`)

[![Python](https://img.shields.io/badge/Python-3.12+-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![PostgreSQL](https://img.shields.io/badge/Database-Neon_asyncpg-4169E1?logo=postgresql&logoColor=white)](https://neon.tech/)

Asynchronous FastAPI backend for **HALO (Healthcare AI Linked Operations)** connected exclusively to **Neon PostgreSQL** via **SQLAlchemy 2.x (`create_async_engine`, `AsyncSession`, `async_sessionmaker`)** and **`asyncpg`**.

> ℹ️ SQLite, `psycopg`, and `psycopg2` are completely removed. There is no local database file and no fallback.

---

## 🚀 Quick Start (Windows PowerShell)

```powershell
cd HALO\server
uv venv .venv --python 3.12
uv pip install --python .venv/Scripts/python.exe -r requirements.txt
copy .env.example .env
# Fill in DATABASE_URL (Neon), JWT_SECRET_KEY, and GEMINI_API_KEY in server/.env

# Apply migrations to Neon PostgreSQL
.\.venv\Scripts\python.exe -m alembic upgrade head

# Start server (reads HOST, PORT, and DEBUG from server/.env automatically)
.\.venv\Scripts\python.exe -m app.main
```

If your virtual environment is already activated:
```powershell
python -m app.main
```

---

## 🧱 Folder Layout

```text
HALO/server/
├── alembic/                 # Async PostgreSQL migrations (NullPool + TLS)
├── alembic.ini              # Reads DATABASE_URL / DIRECT_DATABASE_URL dynamically
├── app/
│   ├── main.py              # FastAPI factory, lifespan, CORS, health probes, __main__ runner
│   ├── core/                # config.py, security.py, exceptions.py, logging.py
│   ├── db/                  # base.py & session.py (asyncpg engine & AsyncSessionLocal)
│   ├── api/v1/              # api.py + endpoints/
│   ├── models/              # SQLAlchemy ORM models (PostgreSQL tables)
│   ├── schemas/             # Pydantic v2 schemas
│   ├── services/            # Business logic & Gemini AI wrapper
│   ├── repositories/        # Async SQLAlchemy data-access queries
│   ├── dependencies/        # get_db, get_current_user, RBAC, ensure_patient_access
│   ├── middleware/          # Security headers, X-Request-ID, SlowAPI rate limiter
│   ├── utils/               # Validators & magic-byte file upload handler
│   └── tests/               # Offline unit tests + optional live asyncpg test
├── .dockerignore
├── .env.example
├── .gitignore
├── Dockerfile
├── pytest.ini
├── requirements.txt
└── README.md
```

---

## 🔧 Common Commands

```powershell
# Alembic migrations
.\.venv\Scripts\python.exe -m alembic current
.\.venv\Scripts\python.exe -m alembic history
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m alembic revision --autogenerate -m "describe change"

# Run automated tests
.\.venv\Scripts\python.exe -m pytest -v

# Check health endpoints
# http://localhost:8000/healthz
# http://localhost:8000/readyz
# http://localhost:8000/api/v1/health
# http://localhost:8000/docs
```

---

⬅️ Back to [../README.md](../README.md) · Database & Docker Guide: [../DATABASE_AND_DEPLOYMENT_GUIDE.md](../DATABASE_AND_DEPLOYMENT_GUIDE.md)
