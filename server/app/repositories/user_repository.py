"""Async user, health profile, consent, activity, and auth-session repository.

Repository Pattern (for beginners):
Every SQLAlchemy query lives in a repository class using ``AsyncSession`` + ``await``.
This separates PostgreSQL data access cleanly from HTTP routes and business rules.
"""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.refresh_token import (
    AuditLog,
    EmailVerificationToken,
    PasswordResetToken,
    RefreshTokenSession,
)
from app.models.user import (
    DoctorPatientConsent,
    PatientHealthProfile,
    User,
    UserActivity,
)


class UserRepository:
    """Async data-access layer for accounts, profiles, consents, and auth tokens."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def get_by_id(self, user_id: UUID, *, with_relations: bool = False) -> User | None:
        stmt = select(User).where(User.id == user_id)
        if with_relations:
            stmt = stmt.options(
                selectinload(User.health_profile),
                selectinload(User.activities),
            )
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_email(self, email: str) -> User | None:
        result = await self.db.execute(select(User).where(User.email == email.strip().lower()))
        return result.scalar_one_or_none()

    async def list_users(self, limit: int = 50, offset: int = 0) -> list[User]:
        result = await self.db.execute(
            select(User).order_by(User.created_at.desc()).limit(limit).offset(offset)
        )
        return list(result.scalars().all())

    async def create_user(self, user: User) -> User:
        self.db.add(user)
        await self.db.flush()
        self.db.add(PatientHealthProfile(user_id=user.id))
        await self.db.flush()
        return user

    async def get_or_create_health_profile(self, user_id: UUID) -> PatientHealthProfile:
        result = await self.db.execute(
            select(PatientHealthProfile).where(PatientHealthProfile.user_id == user_id)
        )
        hp = result.scalar_one_or_none()
        if hp is None:
            hp = PatientHealthProfile(user_id=user_id)
            self.db.add(hp)
            await self.db.flush()
        return hp

    async def add_activity(
        self, user_id: UUID, activity_type: str, title: str, description: str
    ) -> UserActivity:
        activity = UserActivity(
            user_id=user_id,
            activity_type=activity_type,
            title=title,
            description=description,
        )
        self.db.add(activity)
        await self.db.flush()
        return activity

    async def has_active_consent(self, patient_id: UUID, doctor_id: UUID) -> bool:
        result = await self.db.execute(
            select(DoctorPatientConsent.id).where(
                DoctorPatientConsent.patient_id == patient_id,
                DoctorPatientConsent.doctor_id == doctor_id,
                DoctorPatientConsent.is_active.is_(True),
                DoctorPatientConsent.revoked_at.is_(None),
            )
        )
        return result.scalar_one_or_none() is not None

    async def get_refresh_session_by_hash(self, token_hash: str) -> RefreshTokenSession | None:
        result = await self.db.execute(
            select(RefreshTokenSession).where(RefreshTokenSession.token_hash == token_hash)
        )
        return result.scalar_one_or_none()

    async def get_refresh_session_by_jti(self, jti: str) -> RefreshTokenSession | None:
        result = await self.db.execute(
            select(RefreshTokenSession).where(RefreshTokenSession.jti == jti)
        )
        return result.scalar_one_or_none()

    async def list_active_sessions(self, user_id: UUID) -> list[RefreshTokenSession]:
        result = await self.db.execute(
            select(RefreshTokenSession)
            .where(
                RefreshTokenSession.user_id == user_id,
                RefreshTokenSession.is_revoked.is_(False),
                RefreshTokenSession.expires_at > datetime.now(timezone.utc),
            )
            .order_by(RefreshTokenSession.created_at.desc())
        )
        return list(result.scalars().all())

    async def revoke_family(self, family_id: str, reason: str) -> None:
        now = datetime.now(timezone.utc)
        await self.db.execute(
            update(RefreshTokenSession)
            .where(
                RefreshTokenSession.token_family_id == family_id,
                RefreshTokenSession.is_revoked.is_(False),
            )
            .values(is_revoked=True, revoked_at=now, revoked_reason=reason)
        )

    async def revoke_all_user_sessions(self, user_id: UUID, reason: str) -> None:
        now = datetime.now(timezone.utc)
        await self.db.execute(
            update(RefreshTokenSession)
            .where(
                RefreshTokenSession.user_id == user_id,
                RefreshTokenSession.is_revoked.is_(False),
            )
            .values(is_revoked=True, revoked_at=now, revoked_reason=reason)
        )

    async def get_password_reset_token(self, token_hash: str) -> PasswordResetToken | None:
        result = await self.db.execute(
            select(PasswordResetToken).where(PasswordResetToken.token_hash == token_hash)
        )
        return result.scalar_one_or_none()

    async def get_email_verification_token(self, token_hash: str) -> EmailVerificationToken | None:
        result = await self.db.execute(
            select(EmailVerificationToken).where(EmailVerificationToken.token_hash == token_hash)
        )
        return result.scalar_one_or_none()

    async def write_audit_log(
        self,
        *,
        action: str,
        actor_user_id: UUID | None = None,
        target_user_id: UUID | None = None,
        resource_type: str = "auth",
        resource_id: str | None = None,
        outcome: str = "success",
        ip_address: str | None = None,
        user_agent: str | None = None,
        details: dict | None = None,
    ) -> None:
        self.db.add(
            AuditLog(
                actor_user_id=actor_user_id,
                target_user_id=target_user_id,
                action=action,
                resource_type=resource_type,
                resource_id=resource_id,
                outcome=outcome,
                ip_address=ip_address,
                user_agent=(user_agent or "")[:512] or None,
                details=details or {},
            )
        )
