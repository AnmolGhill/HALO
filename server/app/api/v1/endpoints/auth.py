"""Async authentication endpoints mounted at ``/api/v1/auth``."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.security import decode_jwt_token
from app.dependencies.auth import get_current_user
from app.dependencies.database import get_db
from app.middleware.security import limiter
from app.models.user import User
from app.repositories.user_repository import UserRepository
from app.schemas.auth import (
    AuthTokenResponse,
    ChangePasswordRequest,
    ForgotPasswordRequest,
    LoginRequest,
    MessageResponse,
    RefreshSessionItem,
    RegisterRequest,
    RegisterResponse,
    ResendOTPRequest,
    ResetPasswordRequest,
    UserSummary,
    VerifyEmailRequest,
    VerifyOTPRequest,
)
from app.services.auth_service import AuthService, build_user_summary

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _client_meta(request: Request) -> tuple[str | None, str | None]:
    forwarded = request.headers.get("X-Forwarded-For")
    ip = forwarded.split(",")[0].strip() if forwarded else (request.client.host if request.client else None)
    return ip, request.headers.get("User-Agent")


@router.post("/register", response_model=RegisterResponse, status_code=201)
@limiter.limit(settings.auth_rate_limit)
async def register(
    request: Request,
    payload: RegisterRequest,
    db: AsyncSession = Depends(get_db),
) -> RegisterResponse:
    ip, ua = _client_meta(request)
    return await AuthService(db).register(payload, ip_address=ip, user_agent=ua)


@router.post("/verify-otp", response_model=AuthTokenResponse)
@limiter.limit(settings.auth_rate_limit)
async def verify_otp(
    request: Request,
    response: Response,
    payload: VerifyOTPRequest,
    db: AsyncSession = Depends(get_db),
) -> AuthTokenResponse:
    ip, ua = _client_meta(request)
    return await AuthService(db).verify_otp(payload, response, ip_address=ip, user_agent=ua)


@router.post("/resend-otp", response_model=MessageResponse)
@limiter.limit("10/15minutes")
async def resend_otp(
    request: Request,
    payload: ResendOTPRequest,
    db: AsyncSession = Depends(get_db),
) -> MessageResponse:
    ip, ua = _client_meta(request)
    return await AuthService(db).resend_otp(payload, ip_address=ip, user_agent=ua)


@router.post("/login", response_model=AuthTokenResponse)
@limiter.limit(settings.auth_rate_limit)
async def login(
    request: Request,
    response: Response,
    payload: LoginRequest,
    db: AsyncSession = Depends(get_db),
) -> AuthTokenResponse:
    ip, ua = _client_meta(request)
    return await AuthService(db).login(payload, response, ip_address=ip, user_agent=ua)


@router.post("/refresh", response_model=AuthTokenResponse)
@limiter.limit("40/15minutes")
async def refresh_token(
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> AuthTokenResponse:
    ip, ua = _client_meta(request)
    return await AuthService(db).refresh_session(
        refresh_cookie=request.cookies.get(settings.refresh_cookie_name),
        csrf_cookie=request.cookies.get(settings.csrf_cookie_name),
        csrf_header=request.headers.get(settings.csrf_header_name),
        response=response,
        ip_address=ip,
        user_agent=ua,
    )


@router.post("/logout", response_model=MessageResponse)
async def logout(
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> MessageResponse:
    ip, ua = _client_meta(request)
    current_user_id = None
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        try:
            payload = decode_jwt_token(auth_header[7:].strip(), expected_type="access")
            current_user_id = UUID(str(payload["sub"]))
        except Exception:
            current_user_id = None

    return await AuthService(db).logout(
        refresh_cookie=request.cookies.get(settings.refresh_cookie_name),
        csrf_cookie=request.cookies.get(settings.csrf_cookie_name),
        csrf_header=request.headers.get(settings.csrf_header_name),
        current_user_id=current_user_id,
        response=response,
        ip_address=ip,
        user_agent=ua,
    )


@router.post("/verify-email", response_model=MessageResponse)
async def verify_email(
    payload: VerifyEmailRequest,
    db: AsyncSession = Depends(get_db),
) -> MessageResponse:
    return await AuthService(db).verify_email(payload.token)


@router.post("/forgot-password", response_model=MessageResponse)
@limiter.limit("10/15minutes")
async def forgot_password(
    request: Request,
    payload: ForgotPasswordRequest,
    db: AsyncSession = Depends(get_db),
) -> MessageResponse:
    ip, ua = _client_meta(request)
    return await AuthService(db).forgot_password(payload, ip_address=ip, user_agent=ua)


@router.post("/reset-password", response_model=MessageResponse)
@limiter.limit("10/15minutes")
async def reset_password(
    request: Request,
    response: Response,
    payload: ResetPasswordRequest,
    db: AsyncSession = Depends(get_db),
) -> MessageResponse:
    ip, ua = _client_meta(request)
    return await AuthService(db).reset_password(payload, response, ip_address=ip, user_agent=ua)


@router.post("/change-password", response_model=MessageResponse)
async def change_password(
    request: Request,
    response: Response,
    payload: ChangePasswordRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MessageResponse:
    ip, ua = _client_meta(request)
    return await AuthService(db).change_password(
        current_user, payload, response, ip_address=ip, user_agent=ua
    )


@router.get("/me", response_model=UserSummary)
async def get_me(current_user: User = Depends(get_current_user)) -> UserSummary:
    return build_user_summary(current_user)


@router.get("/verify")
async def verify_session(current_user: User = Depends(get_current_user)) -> dict:
    return {"user": build_user_summary(current_user).model_dump(mode="json")}


@router.get("/sessions", response_model=list[RefreshSessionItem])
async def list_sessions(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[RefreshSessionItem]:
    sessions = await UserRepository(db).list_active_sessions(current_user.id)
    return [RefreshSessionItem.model_validate(s) for s in sessions]
