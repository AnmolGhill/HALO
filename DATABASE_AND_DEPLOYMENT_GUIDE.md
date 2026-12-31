# 🗄️ Neon PostgreSQL, Asyncpg, Alembic & Deployment Guide — HALO

[![Database](https://img.shields.io/badge/Database-Neon_PostgreSQL-4169E1?logo=postgresql&logoColor=white)](https://neon.tech/)
[![Driver](https://img.shields.io/badge/Driver-asyncpg_(SQLAlchemy_2.x)-009688)](https://magicstack.github.io/asyncpg/)
[![Docker](https://img.shields.io/badge/Docker-Production_Ready-2496ED?logo=docker&logoColor=white)](https://www.docker.com/)

Operational reference for configuring **Neon PostgreSQL**, running **async Alembic migrations**, launching HALO with **`python -m app.main`**, and deploying cleanly with **Docker** for **HALO v2.0.0**.

---

## 📑 Table of Contents
- [🏗️ Async Database Architecture](#️-async-database-architecture)
- [🌐 Neon Pooled vs. Direct URLs](#-neon-pooled-vs-direct-urls)
- [⚙️ Complete Environment Variables Reference](#️-complete-environment-variables-reference)
- [🔄 Async Alembic Migration Workflow](#-async-alembic-migration-workflow)
- [🐳 Docker & Docker Compose](#-docker--docker-compose)
- [🧹 .gitignore & .dockerignore Verification](#-gitignore--dockerignore-verification)
- [🚀 Production Checklist](#-production-checklist)

---

## 🏗️ Async Database Architecture

HALO connects exclusively to **Neon PostgreSQL** via:
- `create_async_engine()` using `postgresql+asyncpg://`
- `AsyncSession` & `async_sessionmaker` (`AsyncSessionLocal`) in `HALO/server/app/db/session.py`
- Verified TLS using Python's `ssl.create_default_context()` (`connect_args["ssl"]`)
- Connection pool tuning: `pool_pre_ping=True`, `pool_size=5`, `max_overflow=10`, `pool_timeout=30`, `pool_recycle=1800`
- **No SQLite**, **no `psycopg`/`psycopg2`**, and **no local database fallback**

---

## 🌐 Neon Pooled vs. Direct URLs

| Connection Type | Hostname Pattern | Used By | Special Behavior |
|---|---|---|---|
| **Pooled** (PgBouncer) | `ep-xxxx-pooler.<region>.aws.neon.tech` | FastAPI app runtime (`DATABASE_URL`) | Automatically sets `statement_cache_size=0` to prevent prepared-statement collisions |
| **Direct** (non-pooled) | `ep-xxxx.<region>.aws.neon.tech` | Alembic migrations (`DIRECT_DATABASE_URL`) | Automatically derived from `DATABASE_URL` by stripping `-pooler.` if `DIRECT_DATABASE_URL` is unset |

`config.py` also:
- Converts pasted `postgres://` or `postgresql://` URLs automatically to `postgresql+asyncpg://`.
- Strips libpq-only query flags (`sslmode`, `channel_binding`) that `asyncpg.connect()` rejects.
- Raises a validation error immediately if a SQLite or `psycopg` URL is supplied.

---

## ⚙️ Complete Environment Variables Reference

Configure these inside `HALO/server/.env` (never commit `.env`!):

| Variable | Default | Description |
|---|---|---|
| `HOST` | `0.0.0.0` | Bind interface for `python -m app.main` |
| `PORT` | `8000` | Listen port for `python -m app.main` (matches Vite proxy) |
| `DEBUG` | `false` | Enables Uvicorn auto-reload when running `python -m app.main` |
| `ENVIRONMENT` | `development` | `development` \| `staging` \| `production` \| `test` |
| `DATABASE_URL` | *(required)* | Neon PostgreSQL async URL (`postgresql+asyncpg://...`) |
| `DIRECT_DATABASE_URL` | *(optional)* | Direct Neon URL for Alembic DDL migrations |
| `DB_SSL_REQUIRE` | `true` | Require verified TLS via `ssl.SSLContext` |
| `DB_POOL_SIZE` | `5` | SQLAlchemy steady connection pool size |
| `DB_MAX_OVERFLOW` | `10` | Extra temporary burst connections |
| `DB_POOL_TIMEOUT` | `30` | Seconds to wait for a pooled connection |
| `DB_POOL_RECYCLE` | `1800` | Recycle connections every 30 min |
| `JWT_SECRET_KEY` | *(required in prod)* | Strong random string (`>= 32 chars`) |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `15` | Short-lived Bearer access JWT TTL |
| `REFRESH_TOKEN_EXPIRE_DAYS` | `7` | Rotating HttpOnly refresh cookie TTL |
| `COOKIE_SECURE` | `false` | **Must be `true` in production (HTTPS)** |
| `COOKIE_SAMESITE` | `lax` | `lax` \| `strict` \| `none` |
| `CORS_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | Trusted frontend origins (never `*` in prod) |
| `REDIS_URL` | *(optional)* | Shared rate-limit storage for multi-instance prod |
| `GEMINI_API_KEY` | `""` | Google Gemini API key (server-side only) |
| `GEMINI_MODEL` | `gemini-2.5-flash` | Gemini model ID |
| `MAX_UPLOAD_SIZE_MB` | `10` | Max PDF/image upload size |
| `OTP_EXPIRE_MINUTES` | `10` | Email verification 6-digit OTP lifetime |
| `SMTP_HOST` | `smtp.gmail.com` | SMTP server host (auto-defaults to `smtp.gmail.com` if `SMTP_USER` is set) |
| `SMTP_PORT` | `587` | SMTP port (`587` STARTTLS or `465` SSL) |
| `SMTP_USER` | *(optional)* | SMTP account email (e.g., Gmail address) |
| `SMTP_PASSWORD` | *(optional)* | SMTP / Gmail App Password (never commit!) |
| `SMTP_FROM_EMAIL` | `SMTP_USER` | Sender email address (auto-defaults to `SMTP_USER` if blank) |
| `EXPOSE_DEV_TOKENS` | `false` | Returns verification/reset tokens only in dev/test (forced `false` in prod) |

---

## 🔄 Async Alembic Migration Workflow

`HALO/server/alembic/env.py` creates a temporary `AsyncEngine` with `NullPool` and `command_timeout=120.0`, then runs Alembic via `connection.run_sync(do_run_migrations)`.

```powershell
cd HALO\server

# Show applied revision in Neon PostgreSQL
.\.venv\Scripts\python.exe -m alembic current

# View full migration history
.\.venv\Scripts\python.exe -m alembic history

# Apply all pending migrations
.\.venv\Scripts\python.exe -m alembic upgrade head

# Generate a new migration after editing app/models/
.\.venv\Scripts\python.exe -m alembic revision --autogenerate -m "describe change"

# Roll back one revision
.\.venv\Scripts\python.exe -m alembic downgrade -1
```

Existing baseline revision: `780a173b6744` (`initial_halo_schema (native PostgreSQL DDL for Neon)`).

---

## 🐳 Docker & Docker Compose

```powershell
cd HALO
docker compose up --build
```

- Builds `HALO/server/Dockerfile` as a non-root `halo` user (`python:3.12-slim`).
- Injects secrets strictly at runtime via `env_file: ./server/.env`.
- Does **not** create any local SQLite or PostgreSQL container — connects directly to Neon.
- Runs `alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers`.
- Configured container health probe: `GET /healthz`.

---

## 🧹 .gitignore & .dockerignore Verification

| File | Key Rules Enforced |
|---|---|
| `HALO/.gitignore` | Excludes `.env`, `.env.*` (except `*.env.example`), `*.pem`/`*.key`, `.venv/`, `__pycache__/`, caches, `node_modules/`, `client/dist/`, `*.db*`/`*.sqlite*`, `uploads/`, logs, `docker-compose.override.yml` |
| `HALO/.dockerignore` | Excludes `.git/`, `.github/`, `.vscode/`, `.env*`, keys, `.venv/`, caches, `server/app/tests/`, `pytest.ini`, `*.md`, `*.pdf`, `node_modules/`, `client/dist/`, `uploads/`, `output/`, `*.db*`/`*.sqlite*` |
| `HALO/server/.gitignore` | Mirrors Python/secret/upload/DB artifact ignores for `server/` |
| `HALO/server/.dockerignore` | Keeps `server/` image builds free of secrets, virtualenvs, tests, docs, and local artifacts |

---

## 🚀 Production Checklist

1. Set `ENVIRONMENT=production`, `DEBUG=false`, `COOKIE_SECURE=true`, and a 32+ char random `JWT_SECRET_KEY`.
2. Configure exact HTTPS origins in `CORS_ORIGINS` (never `*`).
3. Verify `DATABASE_URL` (and optionally `DIRECT_DATABASE_URL`) point to your production Neon branch.
4. Set `REDIS_URL` for distributed rate limiting when running multiple replicas.
5. Set `GEMINI_API_KEY` via your deployment secret manager.
6. Confirm health probes: `/healthz` (liveness) and `/readyz` (live async Neon readiness).
7. Start locally anytime with:
   ```powershell
   cd HALO\server
   python -m app.main
   ```

---

⬅️ Previous: [AI_CHATBOT_ASSISTANT_WORKFLOW.md](AI_CHATBOT_ASSISTANT_WORKFLOW.md) · Back to [README.md](README.md)
