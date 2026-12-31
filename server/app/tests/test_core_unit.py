"""Core unit tests verifying asyncpg-only config, security, validation, AI helpers, and API routes."""

from __future__ import annotations

import io
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, patch

import bcrypt
import jwt
import pytest
from httpx import ASGITransport, AsyncClient
from PIL import Image
from pydantic import ValidationError

from app.core.config import Settings, settings
from app.core.exceptions import AuthenticationError
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_jwt_token,
    generate_otp_code,
    hash_otp_code,
    hash_password,
    is_legacy_bcrypt_hash,
    sha256_digest,
    verify_password,
)
from app.db.session import build_async_postgresql_engine
from app.main import app
from app.schemas.auth import RegisterRequest
from app.schemas.prediction import HealthRiskPredictionRequest
from app.services.gemini_service import gemini_service
from app.services.medicine_service import SEED_INTERACTIONS
from app.services.prediction_service import compute_risk_assessment
from app.utils.file_handler import detect_mime_from_bytes, sanitize_filename
from app.utils.validators import validate_phone, validate_strong_password


def test_config_enforces_asyncpg_and_strips_libpq_flags() -> None:
    s = Settings(
        database_url=(
            "postgresql://user:pass@ep-demo-pooler.us-east-1.aws.neon.tech/HALO"
            "?sslmode=require&channel_binding=require"
        ),
        jwt_secret_key="x" * 40,
    )
    assert s.database_url.startswith("postgresql+asyncpg://")
    assert "sslmode=" not in s.database_url
    assert "channel_binding=" not in s.database_url
    assert s.is_neon_pooled_url(s.database_url) is True

    # Reject SQLite and psycopg drivers explicitly.
    with pytest.raises(ValidationError):
        Settings(database_url="sqlite:///./local.db", jwt_secret_key="x" * 40)
    with pytest.raises(ValidationError):
        Settings(database_url="postgresql+psycopg://u:p@host/db", jwt_secret_key="x" * 40)
    with pytest.raises(ValueError):
        build_async_postgresql_engine("postgresql+psycopg://u:p@host/db")


def test_password_hashing_and_legacy_bcrypt_upgrade() -> None:
    hashed = hash_password("StrongPass!123")
    assert hashed.startswith("$argon2id$")

    ok, updated = verify_password("StrongPass!123", hashed)
    assert ok is True
    assert updated is None

    bad, _ = verify_password("WrongPass!123", hashed)
    assert bad is False

    legacy = bcrypt.hashpw(b"OldPass123", bcrypt.gensalt(rounds=4)).decode("utf-8")
    assert is_legacy_bcrypt_hash(legacy) is True
    ok_legacy, upgraded_hash = verify_password("OldPass123", legacy)
    assert ok_legacy is True
    assert upgraded_hash is not None and upgraded_hash.startswith("$argon2id$")


def test_jwt_lifecycle_expiry_and_type_checks() -> None:
    access, _jti, _exp = create_access_token("00000000-0000-0000-0000-000000000001", "PATIENT")
    refresh, _rjti, _rexp = create_refresh_token(
        "00000000-0000-0000-0000-000000000001", "PATIENT", "fam-1"
    )

    payload = decode_jwt_token(access, expected_type="access")
    assert payload["role"] == "PATIENT"

    with pytest.raises(AuthenticationError):
        decode_jwt_token(refresh, expected_type="access")

    expired = jwt.encode(
        {
            "sub": "00000000-0000-0000-0000-000000000001",
            "role": "PATIENT",
            "type": "access",
            "jti": "exp-1",
            "iss": settings.jwt_issuer,
            "aud": settings.jwt_audience,
            "iat": int((datetime.now(timezone.utc) - timedelta(hours=2)).timestamp()),
            "exp": int((datetime.now(timezone.utc) - timedelta(hours=1)).timestamp()),
        },
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )
    with pytest.raises(AuthenticationError):
        decode_jwt_token(expired, expected_type="access")

    assert len(sha256_digest(refresh)) == 64

    otp = generate_otp_code()
    assert len(otp) == 6 and otp.isdigit()
    h1 = hash_otp_code("alice@example.com", "email_verification", otp)
    h2 = hash_otp_code("ALICE@example.com", "email_verification", otp)
    h3 = hash_otp_code("alice@example.com", "password_reset", otp)
    assert h1 == h2 and h1 != h3 and len(h1) == 64


def test_validators_and_register_schema() -> None:
    assert validate_strong_password("ValidPass!99") == "ValidPass!99"
    with pytest.raises(ValueError):
        validate_strong_password("weak")

    assert validate_phone("+1 555-010-2222") == "+1 555-010-2222"
    with pytest.raises(ValueError):
        validate_phone("not-a-phone!!!")

    reg = RegisterRequest(
        name="Alice",
        email="ALICE@Example.com",
        password="StrongPassword!123",
        confirmPassword="StrongPassword!123",
    )
    assert reg.email == "alice@example.com"


def test_file_magic_bytes_and_sanitization() -> None:
    assert detect_mime_from_bytes(b"%PDF-1.4\n...") == "application/pdf"
    assert detect_mime_from_bytes(b"plain text") is None

    buf = io.BytesIO()
    Image.new("RGB", (8, 8), color=(10, 20, 30)).save(buf, format="PNG")
    assert detect_mime_from_bytes(buf.getvalue()) == "image/png"
    assert sanitize_filename("../../evil<script>.pdf") == "evil_script_.pdf"


def test_health_risk_scoring_and_gemini_json_parser() -> None:
    low = compute_risk_assessment(
        HealthRiskPredictionRequest(
            age=25,
            sex="female",
            height_cm=168,
            weight_kg=60,
            systolic_bp=115,
            diastolic_bp=75,
            smoker=False,
            physical_activity_minutes_per_week=200,
        )
    )
    assert low["risk_category"] == "LOW"

    high = compute_risk_assessment(
        HealthRiskPredictionRequest(
            age=68,
            sex="male",
            height_cm=170,
            weight_kg=98,
            systolic_bp=152,
            diastolic_bp=94,
            fasting_glucose_mg_dl=135,
            smoker=True,
            physical_activity_minutes_per_week=20,
            family_history_cardiovascular=True,
        )
    )
    assert high["risk_category"] == "HIGH"
    assert high["risk_score"] >= 50
    assert gemini_service.parse_json_response('```json\n{"summary": "ok"}\n```') == {"summary": "ok"}
    assert len(SEED_INTERACTIONS) >= 10


@pytest.mark.asyncio
async def test_async_health_endpoints_security_headers_and_openapi() -> None:
    with patch("app.main.check_database_health", new=AsyncMock(return_value=True)), patch(
        "app.api.v1.api.check_database_health", new=AsyncMock(return_value=True)
    ):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            r1 = await client.get("/api/health")
            assert r1.status_code == 200
            assert r1.json()["database"] == "postgresql+asyncpg"
            assert r1.headers["x-content-type-options"] == "nosniff"
            assert r1.headers["x-frame-options"] == "DENY"
            assert "no-store" in r1.headers["cache-control"]
            assert r1.headers["x-request-id"]

            r2 = await client.get("/api/v1/health")
            assert r2.status_code == 200
            assert r2.json()["success"] is True

            r3 = await client.get("/readyz")
            assert r3.status_code == 200
            assert r3.json()["database"] == "postgresql+asyncpg"

            paths = app.openapi()["paths"]
            assert "/api/v1/auth/register" in paths
            assert "/api/v1/auth/verify-otp" in paths
            assert "/api/v1/auth/resend-otp" in paths
            assert "/api/v1/auth/login" in paths
            assert "/api/v1/auth/refresh" in paths
            assert "/api/v1/reports/analyze" in paths
            assert "/api/v1/medicines/interactions" in paths
            assert "/api/v1/predictions/health-risk" in paths
            assert "/api/v1/ai/diagnosis" in paths
            assert "/api/v1/auth/me" in paths
