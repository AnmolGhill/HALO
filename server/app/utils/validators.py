"""Input validators and sanitization utilities."""

from __future__ import annotations

import re

_PASSWORD_UPPER_RE = re.compile(r"[A-Z]")
_PASSWORD_LOWER_RE = re.compile(r"[a-z]")
_PASSWORD_DIGIT_RE = re.compile(r"\d")
_PASSWORD_SPECIAL_RE = re.compile(r"[^A-Za-z0-9\s]")
_PHONE_RE = re.compile(r"^\+?[0-9()\-\s]{7,20}$")


def validate_strong_password(password: str) -> str:
    """Enforce modern strong password rules without truncating valid Unicode passwords."""
    if len(password) < 8:
        raise ValueError("Password must be at least 8 characters long.")
    if len(password) > 128:
        raise ValueError("Password must not exceed 128 characters.")
    if not _PASSWORD_UPPER_RE.search(password):
        raise ValueError("Password must include at least one uppercase letter.")
    if not _PASSWORD_LOWER_RE.search(password):
        raise ValueError("Password must include at least one lowercase letter.")
    if not _PASSWORD_DIGIT_RE.search(password):
        raise ValueError("Password must include at least one digit.")
    if not _PASSWORD_SPECIAL_RE.search(password):
        raise ValueError("Password must include at least one special character.")
    return password


def validate_phone(phone: str | None) -> str | None:
    if phone is None:
        return None
    cleaned = phone.strip()
    if not cleaned:
        return None
    if not _PHONE_RE.match(cleaned):
        raise ValueError("Enter a valid phone number.")
    return cleaned


def normalize_email(email: str) -> str:
    return email.strip().lower()


def normalize_medicine_name(name: str) -> str:
    return re.sub(r"\s+", " ", name.strip().lower())
