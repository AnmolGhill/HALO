# =============================================================================
# HALO FastAPI Server Dockerfile (Neon PostgreSQL exclusively — NO SQLite)
# Build from repository root OR from `server/`:
#   docker build -t halo-server ./server
# =============================================================================

FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

# Minimal system libraries required for TLS connections and Pillow image validation.
RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq5 \
    libffi8 \
    && rm -rf /var/lib/apt/lists/*

# Run as a non-root user for container security.
RUN groupadd -r halo && useradd -r -g halo -d /app -s /sbin/nologin halo

WORKDIR /app

# Install Python dependencies first so Docker caches this layer across code edits.
COPY requirements.txt ./
RUN pip install --upgrade pip && pip install -r requirements.txt

# Copy Alembic configuration, migrations, and FastAPI application source code.
COPY alembic.ini ./
COPY alembic ./alembic
COPY app ./app

RUN mkdir -p /app/uploads && chown -R halo:halo /app
USER halo

EXPOSE 8000

# Liveness check confirming the FastAPI server process accepts HTTP requests.
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/healthz')" || exit 1

# Apply pending Neon PostgreSQL migrations, then launch Uvicorn.
CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers"]
