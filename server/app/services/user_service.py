"""Async user profile, health profile, settings, activity, and doctor-patient consent service."""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError
from app.models.user import DoctorPatientConsent, User, UserRole
from app.repositories.user_repository import UserRepository
from app.schemas.user import (
    ActivityCreateRequest,
    ConsentGrantRequest,
    HealthProfileUpdateRequest,
    ProfileUpdateRequest,
    SettingsUpdateRequest,
)


def serialize_complete_profile(user: User) -> dict:
    hp = user.health_profile
    return {
        "profile": {
            "name": user.full_name,
            "email": user.email,
            "age": user.age,
            "gender": user.gender or "",
            "phone": user.phone or "",
            "location": user.location or "",
            "emergencyContact": user.emergency_contact or "",
            "photoURL": user.photo_url,
            "createdAt": user.created_at.isoformat(),
            "role": user.role.value,
        },
        "health": {
            "height": (hp.height if hp else None) or "",
            "weight": (hp.weight if hp else None) or "",
            "bloodType": (hp.blood_type if hp else None) or "",
            "heartRate": (hp.heart_rate if hp else None) or "",
            "bloodPressure": (hp.blood_pressure if hp else None) or "",
            "bmi": (hp.bmi if hp else None) or "",
            "dob": (hp.dob if hp else None) or "",
            "gender": (hp.gender if hp else None) or "",
            "allergies": (hp.allergies if hp else None) or [],
            "medications": (hp.medications if hp else None) or [],
            "conditions": (hp.conditions if hp else None) or [],
            "emergencyName": (hp.emergency_name if hp else None) or "",
            "emergencyPhone": (hp.emergency_phone if hp else None) or "",
            "emergencyRelation": (hp.emergency_relation if hp else None) or "",
            "name": user.full_name,
            "email": user.email,
        },
        "settings": user.settings_json
        or {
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
        "activities": [
            {
                "id": str(act.id),
                "type": act.activity_type,
                "title": act.title,
                "description": act.description,
                "timestamp": act.created_at.isoformat(),
            }
            for act in (user.activities or [])[:50]
        ],
    }


class UserService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.repo = UserRepository(db)

    async def get_complete_profile(self, target_user_id: UUID) -> dict:
        user = await self.repo.get_by_id(target_user_id, with_relations=True)
        if user is None:
            raise NotFoundError("User not found.")
        return serialize_complete_profile(user)

    async def update_profile(self, target_user_id: UUID, payload: ProfileUpdateRequest) -> dict:
        user = await self.repo.get_by_id(target_user_id)
        if user is None:
            raise NotFoundError("User not found.")

        data = payload.model_dump(exclude_unset=True)
        if "name" in data and data["name"]:
            user.full_name = data["name"].strip()
        if "age" in data:
            user.age = data["age"]
        if "gender" in data:
            user.gender = data["gender"]
        if "phone" in data:
            user.phone = data["phone"]
        if "location" in data:
            user.location = data["location"]
        if "emergencyContact" in data:
            user.emergency_contact = data["emergencyContact"]
        if "photoURL" in data:
            user.photo_url = data["photoURL"]

        await self.db.commit()
        return {"success": True, "photoURL": user.photo_url}

    async def update_health_profile(
        self, target_user_id: UUID, payload: HealthProfileUpdateRequest
    ) -> dict:
        hp = await self.repo.get_or_create_health_profile(target_user_id)
        data = payload.model_dump(exclude_unset=True)
        field_map = {
            "height": "height",
            "weight": "weight",
            "bloodType": "blood_type",
            "heartRate": "heart_rate",
            "bloodPressure": "blood_pressure",
            "bmi": "bmi",
            "dob": "dob",
            "gender": "gender",
            "allergies": "allergies",
            "medications": "medications",
            "conditions": "conditions",
            "emergencyName": "emergency_name",
            "emergencyPhone": "emergency_phone",
            "emergencyRelation": "emergency_relation",
        }
        for api_key, model_attr in field_map.items():
            if api_key in data:
                setattr(hp, model_attr, data[api_key])

        await self.db.commit()
        return {"success": True}

    async def update_settings(self, target_user_id: UUID, payload: SettingsUpdateRequest) -> dict:
        user = await self.repo.get_by_id(target_user_id)
        if user is None:
            raise NotFoundError("User not found.")

        current = dict(user.settings_json or {})
        incoming = payload.model_dump(exclude_unset=True, exclude_none=True)
        for key, value in incoming.items():
            merged = dict(current.get(key) or {})
            if isinstance(value, dict):
                merged.update(value)
                current[key] = merged
            else:
                current[key] = value
        user.settings_json = current
        await self.db.commit()
        return {"success": True, "settings": current}

    async def add_activity(self, target_user_id: UUID, payload: ActivityCreateRequest) -> dict:
        activity = await self.repo.add_activity(
            user_id=target_user_id,
            activity_type=payload.type,
            title=payload.title,
            description=payload.description,
        )
        await self.db.commit()
        return {
            "success": True,
            "activity": {
                "id": str(activity.id),
                "type": activity.activity_type,
                "title": activity.title,
                "description": activity.description,
                "timestamp": activity.created_at.isoformat(),
            },
        }

    async def grant_doctor_consent(
        self, patient_id: UUID, payload: ConsentGrantRequest
    ) -> DoctorPatientConsent:
        doctor = await self.repo.get_by_id(payload.doctor_id)
        if doctor is None or doctor.role != UserRole.DOCTOR:
            raise NotFoundError("Doctor account not found.")

        result = await self.db.execute(
            select(DoctorPatientConsent).where(
                DoctorPatientConsent.patient_id == patient_id,
                DoctorPatientConsent.doctor_id == payload.doctor_id,
            )
        )
        consent = result.scalar_one_or_none()
        if consent is None:
            consent = DoctorPatientConsent(
                patient_id=patient_id,
                doctor_id=payload.doctor_id,
                scope=payload.scope,
                is_active=True,
                granted_at=datetime.now(timezone.utc),
                revoked_at=None,
            )
            self.db.add(consent)
        else:
            consent.scope = payload.scope
            consent.is_active = True
            consent.granted_at = datetime.now(timezone.utc)
            consent.revoked_at = None

        await self.repo.write_audit_log(
            action="consent.granted",
            actor_user_id=patient_id,
            target_user_id=payload.doctor_id,
            resource_type="consent",
            details={"scope": payload.scope},
        )
        await self.db.commit()
        await self.db.refresh(consent)
        return consent

    async def revoke_doctor_consent(self, patient_id: UUID, doctor_id: UUID) -> dict:
        result = await self.db.execute(
            select(DoctorPatientConsent).where(
                DoctorPatientConsent.patient_id == patient_id,
                DoctorPatientConsent.doctor_id == doctor_id,
            )
        )
        consent = result.scalar_one_or_none()
        if consent is None:
            raise NotFoundError("Consent record not found.")
        consent.is_active = False
        consent.revoked_at = datetime.now(timezone.utc)
        await self.repo.write_audit_log(
            action="consent.revoked",
            actor_user_id=patient_id,
            target_user_id=doctor_id,
            resource_type="consent",
        )
        await self.db.commit()
        return {"success": True, "message": "Consent revoked."}
