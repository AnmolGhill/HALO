"""Async user profile, health profile, doctor consent, and admin RBAC endpoints."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError
from app.dependencies.auth import ensure_patient_access, get_current_user, require_admin
from app.dependencies.database import get_db
from app.models.user import User, UserRole
from app.repositories.user_repository import UserRepository
from app.schemas.auth import UserSummary
from app.schemas.user import (
    ActivityCreateRequest,
    AdminRoleUpdateRequest,
    ConsentGrantRequest,
    ConsentResponse,
    HealthProfileUpdateRequest,
    ProfileUpdateRequest,
    SettingsUpdateRequest,
)
from app.services.auth_service import build_user_summary
from app.services.user_service import UserService

router = APIRouter(prefix="/users", tags=["Users & Profiles"])


@router.get("/me/profile")
async def get_my_complete_profile(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    return {"success": True, "data": await UserService(db).get_complete_profile(current_user.id)}


@router.get("/{user_id}/profile")
async def get_user_complete_profile(
    user_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await ensure_patient_access(actor=current_user, target_patient_id=user_id, db=db, write=False)
    await UserRepository(db).write_audit_log(
        action="patient_profile.read",
        actor_user_id=current_user.id,
        target_user_id=user_id,
        resource_type="profile",
    )
    await db.commit()
    return {"success": True, "data": await UserService(db).get_complete_profile(user_id)}


@router.put("/{user_id}/profile")
async def update_user_profile(
    user_id: UUID,
    payload: ProfileUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await ensure_patient_access(actor=current_user, target_patient_id=user_id, db=db, write=True)
    return await UserService(db).update_profile(user_id, payload)


@router.put("/{user_id}/health")
async def update_user_health(
    user_id: UUID,
    payload: HealthProfileUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await ensure_patient_access(actor=current_user, target_patient_id=user_id, db=db, write=True)
    return await UserService(db).update_health_profile(user_id, payload)


@router.put("/{user_id}/settings")
async def update_user_settings(
    user_id: UUID,
    payload: SettingsUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await ensure_patient_access(actor=current_user, target_patient_id=user_id, db=db, write=True)
    return await UserService(db).update_settings(user_id, payload)


@router.put("/{user_id}/activity")
async def add_user_activity(
    user_id: UUID,
    payload: ActivityCreateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await ensure_patient_access(actor=current_user, target_patient_id=user_id, db=db, write=True)
    return await UserService(db).add_activity(user_id, payload)


@router.post("/me/consents", response_model=ConsentResponse, status_code=201)
async def grant_consent(
    payload: ConsentGrantRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ConsentResponse:
    consent = await UserService(db).grant_doctor_consent(current_user.id, payload)
    return ConsentResponse.model_validate(consent)


@router.delete("/me/consents/{doctor_id}")
async def revoke_consent(
    doctor_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    return await UserService(db).revoke_doctor_consent(current_user.id, doctor_id)


@router.get("", response_model=list[UserSummary])
async def admin_list_users(
    limit: int = 50,
    offset: int = 0,
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> list[UserSummary]:
    users = await UserRepository(db).list_users(limit=min(limit, 200), offset=max(offset, 0))
    return [build_user_summary(u) for u in users]


@router.patch("/{user_id}/role", response_model=UserSummary)
async def admin_update_role(
    user_id: UUID,
    payload: AdminRoleUpdateRequest,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> UserSummary:
    repo = UserRepository(db)
    user = await repo.get_by_id(user_id)
    if user is None:
        raise NotFoundError("User not found.")
    user.role = UserRole(payload.role)
    await repo.write_audit_log(
        action="admin.role_updated",
        actor_user_id=admin.id,
        target_user_id=user.id,
        resource_type="user",
        details={"new_role": user.role.value},
    )
    await db.commit()
    await db.refresh(user)
    return build_user_summary(user)
