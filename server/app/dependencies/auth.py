"""Authentication, role-based access control (RBAC), and patient-record authorization dependencies.

How FastAPI async dependency injection protects routes (for beginners):
Adding ``current_user: User = Depends(get_current_user)`` to any endpoint tells FastAPI to:
1. Read the ``Authorization: Bearer <access_token>`` header.
2. Verify the JWT signature, issuer, audience, expiry, and ``type == "access"``.
3. Asynchronously fetch the active User row from Neon PostgreSQL via ``AsyncSession``.
4. Reject with HTTP 401 before the endpoint code executes if validation fails.
"""

from __future__ import annotations

from collections.abc import Callable
from uuid import UUID

from fastapi import Depends
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import AuthenticationError, AuthorizationError
from app.core.security import decode_jwt_token
from app.dependencies.database import get_db
from app.models.user import User, UserRole
from app.repositories.user_repository import UserRepository

oauth2_scheme = OAuth2PasswordBearer(
    tokenUrl=f"{settings.api_v1_prefix}/auth/login",
    auto_error=False,
)


async def get_current_user(
    token: str | None = Depends(oauth2_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    """Validate Bearer JWT access token and return the active PostgreSQL User."""
    if not token:
        raise AuthenticationError("Authentication credentials were not provided.")

    payload = decode_jwt_token(token, expected_type="access")
    try:
        user_id = UUID(str(payload["sub"]))
    except (ValueError, KeyError) as exc:
        raise AuthenticationError("Invalid authentication token subject.") from exc

    user = await UserRepository(db).get_by_id(user_id)
    if user is None or not user.is_active:
        raise AuthenticationError("User account is unavailable.")
    return user


def require_roles(*allowed_roles: UserRole) -> Callable:
    """Dependency factory ensuring the authenticated user holds one of ``allowed_roles``."""

    async def _role_checker(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in allowed_roles:
            raise AuthorizationError("Insufficient permissions for this resource.")
        return current_user

    return _role_checker


require_admin = require_roles(UserRole.ADMIN)
require_doctor_or_admin = require_roles(UserRole.DOCTOR, UserRole.ADMIN)


async def ensure_patient_access(
    *,
    actor: User,
    target_patient_id: UUID,
    db: AsyncSession,
    write: bool = False,
) -> None:
    """Enforce strict ownership and doctor-consent rules on patient medical records."""
    if actor.id == target_patient_id:
        return

    if actor.role == UserRole.ADMIN:
        return

    if not write and actor.role == UserRole.DOCTOR:
        if await UserRepository(db).has_active_consent(
            patient_id=target_patient_id, doctor_id=actor.id
        ):
            return
        raise AuthorizationError("Active patient consent is required to view this record.")

    raise AuthorizationError("Access denied to this patient record.")
