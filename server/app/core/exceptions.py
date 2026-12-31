"""Centralized application exception hierarchy and FastAPI exception handlers."""

from __future__ import annotations

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.core.logging import get_logger

logger = get_logger("halo.exceptions")


class HaloException(Exception):
    """Base domain exception mapped safely to HTTP JSON responses."""

    def __init__(
        self,
        message: str,
        status_code: int = status.HTTP_400_BAD_REQUEST,
        error_code: str = "BAD_REQUEST",
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.error_code = error_code
        self.headers = headers or {}


class AuthenticationError(HaloException):
    def __init__(
        self,
        message: str = "Authentication required.",
        *,
        clear_cookies: bool = False,
    ) -> None:
        super().__init__(
            message=message,
            status_code=status.HTTP_401_UNAUTHORIZED,
            error_code="UNAUTHORIZED",
            headers={"WWW-Authenticate": "Bearer"},
        )
        self.clear_cookies = clear_cookies


class AuthorizationError(HaloException):
    def __init__(self, message: str = "You do not have permission to perform this action.") -> None:
        super().__init__(
            message=message,
            status_code=status.HTTP_403_FORBIDDEN,
            error_code="FORBIDDEN",
        )


class NotFoundError(HaloException):
    def __init__(self, message: str = "Resource not found.") -> None:
        super().__init__(
            message=message,
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="NOT_FOUND",
        )


class ConflictError(HaloException):
    def __init__(self, message: str = "Resource conflict.") -> None:
        super().__init__(
            message=message,
            status_code=status.HTTP_409_CONFLICT,
            error_code="CONFLICT",
        )


class ExternalServiceError(HaloException):
    def __init__(
        self,
        message: str = "External service could not complete the request.",
        status_code: int = status.HTTP_502_BAD_GATEWAY,
    ) -> None:
        super().__init__(
            message=message,
            status_code=status_code,
            error_code="EXTERNAL_SERVICE_ERROR",
        )


class RateLimitExceededError(HaloException):
    def __init__(self, message: str = "Too many requests. Please try again later.") -> None:
        super().__init__(
            message=message,
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            error_code="RATE_LIMITED",
        )


def _error_response(
    status_code: int,
    message: str,
    error_code: str,
    request: Request,
    details: list[dict] | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    payload: dict = {
        "success": False,
        "error": message,
        "code": error_code,
        "request_id": getattr(request.state, "request_id", None),
    }
    if details is not None:
        payload["details"] = details
    return JSONResponse(status_code=status_code, content=payload, headers=headers)


def register_exception_handlers(app: FastAPI) -> None:
    """Attach centralized, leak-free exception handlers to the FastAPI app."""

    @app.exception_handler(HaloException)
    async def halo_exception_handler(request: Request, exc: HaloException) -> JSONResponse:
        resp = _error_response(
            status_code=exc.status_code,
            message=exc.message,
            error_code=exc.error_code,
            request=request,
            headers=exc.headers,
        )
        if getattr(exc, "clear_cookies", False):
            from app.services.auth_service import clear_auth_cookies

            clear_auth_cookies(resp)
        return resp

    @app.exception_handler(HTTPException)
    async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
        message = exc.detail if isinstance(exc.detail, str) else "Request failed."
        return _error_response(
            status_code=exc.status_code,
            message=message,
            error_code=f"HTTP_{exc.status_code}",
            request=request,
            headers=getattr(exc, "headers", None),
        )

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        sanitized_errors = []
        for err in exc.errors():
            loc = ".".join(str(part) for part in err.get("loc", []) if part != "body")
            sanitized_errors.append(
                {
                    "field": loc or "body",
                    "message": err.get("msg", "Invalid value"),
                }
            )
        summary = sanitized_errors[0]["message"] if sanitized_errors else "Invalid request payload."
        return _error_response(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            message=summary,
            error_code="VALIDATION_ERROR",
            request=request,
            details=sanitized_errors,
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.exception(
            "Unhandled server error",
            extra={
                "request_id": getattr(request.state, "request_id", None),
                "method": request.method,
                "path": request.url.path,
            },
        )
        return _error_response(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            message="An internal server error occurred.",
            error_code="INTERNAL_ERROR",
            request=request,
        )
