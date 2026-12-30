"""Security headers, request ID correlation, and structured request logging middleware."""

from __future__ import annotations

import time
from uuid import uuid4

from slowapi import Limiter
from slowapi.util import get_remote_address
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger("halo.http")


def create_limiter() -> Limiter:
    """Create SlowAPI rate limiter backed by Redis when configured, else in-memory."""
    storage_uri = settings.redis_url if settings.redis_url else "memory://"
    return Limiter(
        key_func=get_remote_address,
        default_limits=[settings.default_rate_limit],
        storage_uri=storage_uri,
        headers_enabled=False,
    )


limiter = create_limiter()


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Attach hardened security headers, no-store cache policy, and correlation IDs."""

    async def dispatch(self, request: Request, call_next) -> Response:
        request_id = request.headers.get("X-Request-ID") or uuid4().hex
        request.state.request_id = request_id
        started = time.perf_counter()

        response = await call_next(request)

        duration_ms = round((time.perf_counter() - started) * 1000, 2)
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        response.headers["X-XSS-Protection"] = "0"
        if request.url.path.startswith("/api"):
            response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, private"
            response.headers["Pragma"] = "no-cache"
        if settings.environment == "production":
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"

        logger.info(
            "HTTP request completed",
            extra={
                "request_id": request_id,
                "method": request.method,
                "path": request.url.path,
                "status_code": response.status_code,
                "duration_ms": duration_ms,
            },
        )
        return response
