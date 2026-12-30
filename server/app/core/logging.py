"""Structured logging with PII and secret redaction."""

from __future__ import annotations

import json
import logging
import re
import sys
from datetime import datetime, timezone
from typing import Any

SENSITIVE_KEYS = {
    "password",
    "password_hash",
    "token",
    "access_token",
    "refresh_token",
    "authorization",
    "cookie",
    "set-cookie",
    "api_key",
    "gemini_api_key",
    "secret",
    "csrf_token",
    "reset_token",
}

_BEARER_RE = re.compile(r"(Bearer\s+)[A-Za-z0-9._\-]+", re.IGNORECASE)
_JWT_RE = re.compile(r"\beyJ[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+\b")


def sanitize_value(key: str, value: Any) -> Any:
    """Mask values belonging to sensitive fields or containing credential patterns."""
    if key.lower() in SENSITIVE_KEYS:
        return "[REDACTED]"
    if isinstance(value, str):
        redacted = _BEARER_RE.sub(r"\1[REDACTED]", value)
        redacted = _JWT_RE.sub("[REDACTED_JWT]", redacted)
        return redacted
    if isinstance(value, dict):
        return {k: sanitize_value(str(k), v) for k, v in value.items()}
    return value


class StructuredJsonFormatter(logging.Formatter):
    """Render log records as single-line JSON suitable for cloud log aggregation."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": sanitize_value("message", record.getMessage()),
        }
        for attr in ("request_id", "method", "path", "status_code", "duration_ms", "user_id", "action"):
            val = getattr(record, attr, None)
            if val is not None:
                payload[attr] = sanitize_value(attr, val)
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False)


def configure_logging(level: str = "INFO") -> None:
    """Configure root logger once with structured JSON formatting."""
    root = logging.getLogger()
    root.setLevel(getattr(logging, level.upper(), logging.INFO))
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(StructuredJsonFormatter())
    root.handlers.clear()
    root.addHandler(handler)
    # Reduce noisy third-party loggers
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)
    logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(name)
