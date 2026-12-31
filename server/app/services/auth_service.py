"""Async authentication, JWT rotation, brute-force lockout, email verification, and password management."""

from __future__ import annotations

import secrets
from datetime import datetime, timedelta, timezone
from uuid import UUID

from fastapi import Response
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import AuthenticationError, ConflictError, HaloException
from app.core.logging import get_logger
from app.core.security import (
    constant_time_compare,
    create_access_token,
    create_refresh_token,
    decode_jwt_token,
    generate_csrf_token,
    generate_otp_code,
    generate_secure_token,
    hash_otp_code,
    hash_password,
    sha256_digest,
    verify_password,
)
from app.models.refresh_token import (
    EmailVerificationToken,
    PasswordResetToken,
    RefreshTokenSession,
)
from app.models.user import User, UserRole
from app.repositories.user_repository import UserRepository
from app.schemas.auth import (
    AuthTokenResponse,
    ChangePasswordRequest,
    ForgotPasswordRequest,
    LoginRequest,
    MessageResponse,
    RegisterRequest,
    RegisterResponse,
    ResendOTPRequest,
    ResetPasswordRequest,
    UserSummary,
    VerifyOTPRequest,
)
from app.services.email_service import send_verification_otp_email

logger = get_logger("halo.auth")

MAX_FAILED_LOGIN_ATTEMPTS = 5
LOCKOUT_DURATION_MINUTES = 15

# Dummy Argon2 hash verified on unknown emails to prevent timing-based user enumeration.
_DUMMY_HASH = hash_password("Halo!Dummy-Timing-Mitigation-2026#")


def _as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def build_user_summary(user: User) -> UserSummary:
    return UserSummary(
        id=user.id,
        uid=str(user.id),
        email=user.email,
        full_name=user.full_name,
        displayName=user.full_name,
        phone=user.phone,
        age=user.age,
        role=user.role,
        is_email_verified=user.is_email_verified,
        created_at=user.created_at,
        metadata={"creationTime": user.created_at.isoformat()},
    )


def set_auth_cookies(response: Response, refresh_token: str, csrf_token: str) -> None:
    """Set HttpOnly refresh cookie and readable CSRF double-submit cookie."""
    max_age = settings.refresh_token_expire_days * 24 * 3600
    cookie_path = f"{settings.api_v1_prefix}/auth"
    response.set_cookie(
        key=settings.refresh_cookie_name,
        value=refresh_token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        domain=settings.cookie_domain,
        path=cookie_path,
        max_age=max_age,
    )
    response.set_cookie(
        key=settings.csrf_cookie_name,
        value=csrf_token,
        httponly=False,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        domain=settings.cookie_domain,
        path="/",
        max_age=max_age,
    )


def clear_auth_cookies(response: Response) -> None:
    response.delete_cookie(
        key=settings.refresh_cookie_name,
        path=f"{settings.api_v1_prefix}/auth",
        domain=settings.cookie_domain,
    )
    response.delete_cookie(
        key=settings.csrf_cookie_name,
        path="/",
        domain=settings.cookie_domain,
    )


class AuthService:
    """Async business logic for registration, login, session rotation, and password lifecycle."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.users = UserRepository(db)

    async def _issue_token_pair(
        self,
        user: User,
        response: Response,
        *,
        family_id: str | None = None,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> tuple[str, str, str, int]:
        token_family = family_id or secrets.token_urlsafe(18)
        access_token, _access_jti, _access_exp = create_access_token(user.id, user.role.value)
        refresh_token, refresh_jti, refresh_exp = create_refresh_token(
            user.id, user.role.value, token_family
        )
        csrf_token = generate_csrf_token()

        self.db.add(
            RefreshTokenSession(
                user_id=user.id,
                jti=refresh_jti,
                token_hash=sha256_digest(refresh_token),
                token_family_id=token_family,
                user_agent=(user_agent or "")[:512] or None,
                ip_address=(ip_address or "")[:64] or None,
                expires_at=refresh_exp,
            )
        )
        await self.db.flush()

        set_auth_cookies(response, refresh_token, csrf_token)
        return access_token, refresh_jti, csrf_token, settings.access_token_expire_minutes * 60

    async def _create_email_otp(self, user: User) -> str:
        """Invalidate prior unused OTPs for this user and store a fresh HMAC-SHA256 6-digit OTP."""
        now = datetime.now(timezone.utc)
        await self.db.execute(
            update(EmailVerificationToken)
            .where(
                EmailVerificationToken.user_id == user.id,
                EmailVerificationToken.used_at.is_(None),
            )
            .values(used_at=now)
        )
        otp_code = generate_otp_code()
        self.db.add(
            EmailVerificationToken(
                user_id=user.id,
                token_hash=hash_otp_code(user.email, "email_verification", otp_code),
                expires_at=now + timedelta(minutes=settings.otp_expire_minutes),
            )
        )
        await self.db.flush()
        return otp_code

    async def register(
        self,
        payload: RegisterRequest,
        *,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> RegisterResponse:
        if await self.users.get_by_email(payload.email) is not None:
            raise ConflictError("An account with this email is already registered.")

        user = User(
            email=payload.email,
            full_name=payload.full_name,
            password_hash=hash_password(payload.password),
            phone=payload.phone,
            age=payload.age,
            role=UserRole.PATIENT,
            is_active=True,
            is_email_verified=False,
            settings_json={
                "notifications": {
                    "healthReminders": False,
                    "appointmentAlerts": False,
                    "medicationReminders": False,
                },
                "privacy": {
                    "profileVisibility": "private",
                    "dataSharing": False,
                },
            },
        )
        await self.users.create_user(user)
        otp_code = await self._create_email_otp(user)
        await self.users.write_audit_log(
            action="auth.register",
            actor_user_id=user.id,
            target_user_id=user.id,
            ip_address=ip_address,
            user_agent=user_agent,
        )
        await self.db.commit()

        email_sent = await send_verification_otp_email(
            to_email=user.email,
            full_name=user.full_name,
            otp_code=otp_code,
        )
        message = (
            "Verification code sent to your email. Please enter the 6-digit code to activate your account."
            if email_sent
            else "Account created, but we could not send the verification email. Please check SMTP settings and try Resend Code."
        )
        return RegisterResponse(
            requires_verification=True,
            email=user.email,
            message=message,
            email_sent=email_sent,
            dev_otp=otp_code if (settings.expose_dev_tokens and not email_sent) else None,
        )

    async def verify_otp(
        self,
        payload: VerifyOTPRequest,
        response: Response,
        *,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> AuthTokenResponse:
        now = datetime.now(timezone.utc)
        user = await self.users.get_by_email(payload.email)
        if user is None or not user.is_active:
            raise HaloException(
                "Invalid or expired verification code.",
                status_code=400,
                error_code="INVALID_OTP",
            )

        otp_hash = hash_otp_code(user.email, "email_verification", payload.otp)
        token_record = await self.users.get_email_verification_token(otp_hash)
        if (
            token_record is None
            or token_record.user_id != user.id
            or token_record.used_at is not None
            or (_as_utc(token_record.expires_at) or now) <= now
        ):
            raise HaloException(
                "Invalid or expired verification code.",
                status_code=400,
                error_code="INVALID_OTP",
            )

        token_record.used_at = now
        user.is_email_verified = True
        access_token, _jti, csrf_token, expires_in = await self._issue_token_pair(
            user, response, ip_address=ip_address, user_agent=user_agent
        )
        await self.users.write_audit_log(
            action="auth.email_verified_otp",
            actor_user_id=user.id,
            target_user_id=user.id,
            ip_address=ip_address,
            user_agent=user_agent,
        )
        await self.db.commit()
        await self.db.refresh(user)

        return AuthTokenResponse(
            token=access_token,
            access_token=access_token,
            expires_in=expires_in,
            csrf_token=csrf_token,
            user=build_user_summary(user),
            email_verification_required=False,
        )

    async def resend_otp(
        self,
        payload: ResendOTPRequest,
        *,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> MessageResponse:
        user = await self.users.get_by_email(payload.email)
        dev_otp: str | None = None
        if user is not None and user.is_active and not user.is_email_verified:
            otp_code = await self._create_email_otp(user)
            await self.users.write_audit_log(
                action="auth.otp_resent",
                actor_user_id=user.id,
                target_user_id=user.id,
                ip_address=ip_address,
                user_agent=user_agent,
            )
            await self.db.commit()
            sent = await send_verification_otp_email(
                to_email=user.email,
                full_name=user.full_name,
                otp_code=otp_code,
            )
            if settings.expose_dev_tokens and not sent:
                dev_otp = otp_code

        return MessageResponse(
            message="If an unverified account matches that email, a new verification code has been sent.",
            dev_token=dev_otp,
        )

    async def login(
        self,
        payload: LoginRequest,
        response: Response,
        *,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> AuthTokenResponse:
        now = datetime.now(timezone.utc)
        user = await self.users.get_by_email(payload.email)

        if user is None:
            verify_password(payload.password, _DUMMY_HASH)
            await self.users.write_audit_log(
                action="auth.login_failed",
                outcome="failure",
                ip_address=ip_address,
                user_agent=user_agent,
                details={"reason": "invalid_credentials"},
            )
            await self.db.commit()
            raise AuthenticationError("Invalid email or password.")

        locked_until = _as_utc(user.locked_until)
        if locked_until and locked_until > now:
            await self.users.write_audit_log(
                action="auth.login_blocked_lockout",
                actor_user_id=user.id,
                target_user_id=user.id,
                outcome="failure",
                ip_address=ip_address,
                user_agent=user_agent,
            )
            await self.db.commit()
            raise HaloException(
                "Account temporarily locked due to too many failed attempts. Please try again later.",
                status_code=429,
                error_code="ACCOUNT_LOCKED",
            )

        is_valid, updated_hash = verify_password(payload.password, user.password_hash)
        if not is_valid or not user.is_active:
            user.failed_login_attempts += 1
            if user.failed_login_attempts >= MAX_FAILED_LOGIN_ATTEMPTS:
                user.locked_until = now + timedelta(minutes=LOCKOUT_DURATION_MINUTES)
            await self.users.write_audit_log(
                action="auth.login_failed",
                actor_user_id=user.id,
                target_user_id=user.id,
                outcome="failure",
                ip_address=ip_address,
                user_agent=user_agent,
                details={"attempts": user.failed_login_attempts},
            )
            await self.db.commit()
            raise AuthenticationError("Invalid email or password.")

        if not user.is_email_verified:
            raise HaloException(
                "Please verify your email address before signing in.",
                status_code=403,
                error_code="EMAIL_NOT_VERIFIED",
            )

        user.failed_login_attempts = 0
        user.locked_until = None
        if updated_hash:
            user.password_hash = updated_hash
            logger.info("Upgraded password hash to modern Argon2id", extra={"user_id": str(user.id)})

        access_token, _jti, csrf_token, expires_in = await self._issue_token_pair(
            user, response, ip_address=ip_address, user_agent=user_agent
        )
        await self.users.write_audit_log(
            action="auth.login",
            actor_user_id=user.id,
            target_user_id=user.id,
            ip_address=ip_address,
            user_agent=user_agent,
        )
        await self.db.commit()
        await self.db.refresh(user)

        return AuthTokenResponse(
            token=access_token,
            access_token=access_token,
            expires_in=expires_in,
            csrf_token=csrf_token,
            user=build_user_summary(user),
            email_verification_required=not user.is_email_verified,
        )

    async def refresh_session(
        self,
        *,
        refresh_cookie: str | None,
        csrf_cookie: str | None,
        csrf_header: str | None,
        response: Response,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> AuthTokenResponse:
        if not refresh_cookie:
            raise AuthenticationError(
                "Refresh session is missing. Please sign in again.",
                clear_cookies=True,
            )

        if not constant_time_compare(csrf_cookie, csrf_header):
            raise AuthenticationError("CSRF validation failed.", clear_cookies=True)

        try:
            payload = decode_jwt_token(refresh_cookie, expected_type="refresh")
        except AuthenticationError as exc:
            raise AuthenticationError(exc.message, clear_cookies=True) from exc
        token_hash = sha256_digest(refresh_cookie)
        now = datetime.now(timezone.utc)

        session_record = await self.users.get_refresh_session_by_hash(token_hash)
        if session_record is None:
            raise AuthenticationError(
                "Refresh session not found. Please sign in again.",
                clear_cookies=True,
            )

        if session_record.is_revoked:
            await self.users.revoke_family(
                session_record.token_family_id, reason="token_reuse_detected"
            )
            await self.users.write_audit_log(
                action="auth.refresh_reuse_detected",
                actor_user_id=session_record.user_id,
                target_user_id=session_record.user_id,
                outcome="failure",
                ip_address=ip_address,
                user_agent=user_agent,
            )
            await self.db.commit()
            raise AuthenticationError(
                "Session invalidated for security. Please sign in again.",
                clear_cookies=True,
            )

        expires_at = _as_utc(session_record.expires_at)
        if not expires_at or expires_at <= now:
            session_record.is_revoked = True
            session_record.revoked_at = now
            session_record.revoked_reason = "expired"
            await self.db.commit()
            raise AuthenticationError(
                "Refresh session expired. Please sign in again.",
                clear_cookies=True,
            )

        try:
            user_id = UUID(str(payload["sub"]))
        except (ValueError, KeyError) as exc:
            raise AuthenticationError("Invalid refresh session.", clear_cookies=True) from exc

        user = await self.users.get_by_id(user_id)
        if user is None or not user.is_active:
            raise AuthenticationError("User account is unavailable.", clear_cookies=True)

        access_token, new_jti, csrf_token, expires_in = await self._issue_token_pair(
            user,
            response,
            family_id=session_record.token_family_id,
            ip_address=ip_address,
            user_agent=user_agent,
        )
        session_record.is_revoked = True
        session_record.revoked_at = now
        session_record.last_used_at = now
        session_record.revoked_reason = "rotated"
        session_record.replaced_by_jti = new_jti

        await self.users.write_audit_log(
            action="auth.token_refreshed",
            actor_user_id=user.id,
            target_user_id=user.id,
            ip_address=ip_address,
            user_agent=user_agent,
        )
        await self.db.commit()

        return AuthTokenResponse(
            token=access_token,
            access_token=access_token,
            expires_in=expires_in,
            csrf_token=csrf_token,
            user=build_user_summary(user),
            email_verification_required=not user.is_email_verified,
        )

    async def logout(
        self,
        *,
        refresh_cookie: str | None,
        csrf_cookie: str | None,
        csrf_header: str | None,
        current_user_id: UUID | None,
        response: Response,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> MessageResponse:
        now = datetime.now(timezone.utc)
        if refresh_cookie:
            if current_user_id is None and not constant_time_compare(csrf_cookie, csrf_header):
                raise AuthenticationError("CSRF validation failed.")
            session_record = await self.users.get_refresh_session_by_hash(
                sha256_digest(refresh_cookie)
            )
            if session_record is not None:
                await self.users.revoke_family(session_record.token_family_id, reason="user_logout")
                await self.users.write_audit_log(
                    action="auth.logout",
                    actor_user_id=session_record.user_id,
                    target_user_id=session_record.user_id,
                    ip_address=ip_address,
                    user_agent=user_agent,
                )
        elif current_user_id is not None:
            await self.users.revoke_all_user_sessions(current_user_id, reason="user_logout")
            await self.users.write_audit_log(
                action="auth.logout_all",
                actor_user_id=current_user_id,
                target_user_id=current_user_id,
                ip_address=ip_address,
                user_agent=user_agent,
                details={"timestamp": now.isoformat()},
            )

        await self.db.commit()
        clear_auth_cookies(response)
        return MessageResponse(message="Signed out successfully.")

    async def verify_email(self, raw_token: str) -> MessageResponse:
        now = datetime.now(timezone.utc)
        token_record = await self.users.get_email_verification_token(sha256_digest(raw_token))
        if (
            token_record is None
            or token_record.used_at is not None
            or (_as_utc(token_record.expires_at) or now) <= now
        ):
            raise HaloException(
                "Invalid or expired email verification token.",
                status_code=400,
                error_code="INVALID_VERIFICATION_TOKEN",
            )
        user = await self.users.get_by_id(token_record.user_id)
        if user is None:
            raise HaloException("Account not found.", status_code=404, error_code="NOT_FOUND")
        user.is_email_verified = True
        token_record.used_at = now
        await self.users.write_audit_log(
            action="auth.email_verified",
            actor_user_id=user.id,
            target_user_id=user.id,
        )
        await self.db.commit()
        return MessageResponse(message="Email address verified successfully.")

    async def forgot_password(
        self,
        payload: ForgotPasswordRequest,
        *,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> MessageResponse:
        user = await self.users.get_by_email(payload.email)
        dev_token: str | None = None

        if user is not None and user.is_active:
            now = datetime.now(timezone.utc)
            await self.db.execute(
                update(PasswordResetToken)
                .where(
                    PasswordResetToken.user_id == user.id,
                    PasswordResetToken.used_at.is_(None),
                )
                .values(used_at=now)
            )
            raw_token = generate_secure_token(32)
            self.db.add(
                PasswordResetToken(
                    user_id=user.id,
                    token_hash=sha256_digest(raw_token),
                    expires_at=now + timedelta(minutes=settings.password_reset_expire_minutes),
                )
            )
            await self.users.write_audit_log(
                action="auth.password_reset_requested",
                actor_user_id=user.id,
                target_user_id=user.id,
                ip_address=ip_address,
                user_agent=user_agent,
            )
            await self.db.commit()
            if settings.expose_dev_tokens:
                dev_token = raw_token

        return MessageResponse(
            message="If an account matches that email, a password reset link has been sent.",
            dev_token=dev_token,
        )

    async def reset_password(
        self,
        payload: ResetPasswordRequest,
        response: Response,
        *,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> MessageResponse:
        now = datetime.now(timezone.utc)
        token_record = await self.users.get_password_reset_token(sha256_digest(payload.token))
        if (
            token_record is None
            or token_record.used_at is not None
            or (_as_utc(token_record.expires_at) or now) <= now
        ):
            raise HaloException(
                "Invalid or expired password reset token.",
                status_code=400,
                error_code="INVALID_RESET_TOKEN",
            )

        user = await self.users.get_by_id(token_record.user_id)
        if user is None or not user.is_active:
            raise HaloException("Account is unavailable.", status_code=404, error_code="NOT_FOUND")

        user.password_hash = hash_password(payload.new_password)
        if not user.is_email_verified:
            raise HaloException(
                "Please verify your email address before signing in.",
                status_code=403,
                error_code="EMAIL_NOT_VERIFIED",
            )

        user.failed_login_attempts = 0
        user.locked_until = None
        token_record.used_at = now
        await self.users.revoke_all_user_sessions(user.id, reason="password_reset")
        await self.users.write_audit_log(
            action="auth.password_reset_completed",
            actor_user_id=user.id,
            target_user_id=user.id,
            ip_address=ip_address,
            user_agent=user_agent,
        )
        await self.db.commit()
        clear_auth_cookies(response)
        return MessageResponse(
            message="Password has been reset. Please sign in with your new password."
        )

    async def change_password(
        self,
        user: User,
        payload: ChangePasswordRequest,
        response: Response,
        *,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> MessageResponse:
        is_valid, _ = verify_password(payload.current_password, user.password_hash)
        if not is_valid:
            await self.users.write_audit_log(
                action="auth.password_change_failed",
                actor_user_id=user.id,
                target_user_id=user.id,
                outcome="failure",
                ip_address=ip_address,
                user_agent=user_agent,
            )
            await self.db.commit()
            raise AuthenticationError("Current password is incorrect.")

        user.password_hash = hash_password(payload.new_password)
        await self.users.revoke_all_user_sessions(user.id, reason="password_changed")
        await self.users.write_audit_log(
            action="auth.password_changed",
            actor_user_id=user.id,
            target_user_id=user.id,
            ip_address=ip_address,
            user_agent=user_agent,
        )
        await self.db.commit()
        clear_auth_cookies(response)
        return MessageResponse(message="Password changed successfully. Please sign in again.")
