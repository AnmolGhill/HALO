"""Cryptographic utilities: Argon2id hashing, legacy bcrypt verification, JWT tokens, and CSRF tokens.

For beginners:
- ``hash_password()`` uses **Argon2id**, the recommended modern password hash algorithm.
- ``verify_password()`` also accepts older bcrypt hashes so migrated users can log in
  without resetting their passwords; it returns a fresh Argon2id hash to auto-upgrade them.
- ``create_access_token()`` creates short-lived JWTs (sent in memory via Authorization header).
- ``create_refresh_token()`` creates longer-lived JWTs (stored in HttpOnly cookies + hashed in DB).
"""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Literal
from uuid import UUID

import bcrypt
import jwt
from pwdlib import PasswordHash
from pwdlib.hashers.argon2 import Argon2Hasher

from app.core.config import settings
from app.core.exceptions import AuthenticationError

# Modern Argon2id hasher via pwdlib (recommended FastAPI password hashing approach).
password_hasher = PasswordHash((Argon2Hasher(),))

_BCRYPT_RE = re.compile(r"^\$2[aby]\$\d{2}\$[./A-Za-z0-9]{53}$")

TokenType = Literal["access", "refresh"]


def hash_password(plain_password: str) -> str:
    """Hash a plain-text password using Argon2id."""
    return password_hasher.hash(plain_password)


def is_legacy_bcrypt_hash(stored_hash: str) -> bool:
    """Detect legacy bcrypt hashes so existing users can transparently upgrade to Argon2id."""
    return bool(_BCRYPT_RE.match(stored_hash or ""))


def verify_password(plain_password: str, stored_hash: str) -> tuple[bool, str | None]:
    """Verify a password against Argon2id or legacy bcrypt hashes.

    Returns (is_valid, updated_hash_or_none). When a legacy bcrypt hash or outdated
    Argon2 parameters verify successfully, returns a fresh Argon2id hash so callers
    can transparently upgrade the stored password hash on login.
    """
    if not plain_password or not stored_hash:
        return False, None

    if is_legacy_bcrypt_hash(stored_hash):
        try:
            password_bytes = plain_password.encode("utf-8")
            if len(password_bytes) > 72:
                return False, None
            valid = bcrypt.checkpw(password_bytes, stored_hash.encode("utf-8"))
        except ValueError:
            return False, None
        return (True, hash_password(plain_password)) if valid else (False, None)

    try:
        valid, updated_hash = password_hasher.verify_and_update(plain_password, stored_hash)
    except Exception:
        return False, None
    return valid, updated_hash


def sha256_digest(raw_value: str) -> str:
    """Compute a deterministic SHA-256 hex digest for storing opaque/JWT tokens safely."""
    return hashlib.sha256(raw_value.encode("utf-8")).hexdigest()


def generate_secure_token(nbytes: int = 32) -> str:
    """Generate a URL-safe cryptographically secure random token."""
    return secrets.token_urlsafe(nbytes)


def generate_otp_code() -> str:
    """Generate a cryptographically secure 6-digit numeric OTP code."""
    return f"{secrets.randbelow(1_000_000):06d}"


def hash_otp_code(email: str, purpose: str, otp_code: str) -> str:
    """Compute a domain-separated HMAC-SHA256 digest so raw OTPs are never stored in DB."""
    message = f"{email.strip().lower()}:{purpose}:{otp_code.strip()}".encode("utf-8")
    key = settings.jwt_secret_key.encode("utf-8")
    return hmac.new(key, message, hashlib.sha256).hexdigest()


def generate_csrf_token() -> str:
    """Generate a CSRF double-submit token."""
    return secrets.token_urlsafe(32)


def create_jwt_token(
    *,
    subject: str | UUID,
    role: str,
    token_type: TokenType,
    expires_delta: timedelta,
    jti: str | None = None,
    family_id: str | None = None,
) -> tuple[str, str, datetime]:
    """Create a signed JWT token with standard security claims.

    Returns (encoded_token, jti, expires_at_utc).
    """
    now = datetime.now(timezone.utc)
    expires_at = now + expires_delta
    token_jti = jti or secrets.token_urlsafe(18)

    payload: dict[str, Any] = {
        "sub": str(subject),
        "role": role,
        "type": token_type,
        "jti": token_jti,
        "iss": settings.jwt_issuer,
        "aud": settings.jwt_audience,
        "iat": int(now.timestamp()),
        "nbf": int(now.timestamp()),
        "exp": int(expires_at.timestamp()),
    }
    if family_id:
        payload["fam"] = family_id

    encoded = jwt.encode(
        payload,
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )
    return encoded, token_jti, expires_at


def create_access_token(subject: str | UUID, role: str) -> tuple[str, str, datetime]:
    return create_jwt_token(
        subject=subject,
        role=role,
        token_type="access",
        expires_delta=timedelta(minutes=settings.access_token_expire_minutes),
    )


def create_refresh_token(
    subject: str | UUID,
    role: str,
    family_id: str,
) -> tuple[str, str, datetime]:
    return create_jwt_token(
        subject=subject,
        role=role,
        token_type="refresh",
        expires_delta=timedelta(days=settings.refresh_token_expire_days),
        family_id=family_id,
    )


def decode_jwt_token(token: str, expected_type: TokenType) -> dict[str, Any]:
    """Decode and strictly validate JWT signature, expiration, issuer, audience, and type."""
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
            issuer=settings.jwt_issuer,
            audience=settings.jwt_audience,
            options={"require": ["sub", "exp", "iat", "jti", "type"]},
        )
    except jwt.ExpiredSignatureError as exc:
        raise AuthenticationError("Token has expired.") from exc
    except jwt.InvalidTokenError as exc:
        raise AuthenticationError("Invalid authentication token.") from exc

    if payload.get("type") != expected_type:
        raise AuthenticationError("Invalid token type.")

    return payload


def constant_time_compare(a: str | None, b: str | None) -> bool:
    """Compare two secrets in constant time to mitigate timing attacks."""
    if not a or not b:
        return False
    return secrets.compare_digest(a, b)
