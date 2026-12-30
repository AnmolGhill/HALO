"""User profile, health data, settings, activity, and consent schemas."""

from __future__ import annotations

import re
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.user import UserRole
from app.utils.validators import validate_phone

_PHOTO_DATA_URL_RE = re.compile(r"^data:image/(jpeg|png|webp|gif);base64,[A-Za-z0-9+/]+=*$")


class ProfileUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=120)
    age: int | str | None = None
    gender: str | None = Field(default=None, max_length=64)
    phone: str | None = Field(default=None, max_length=32)
    location: str | None = Field(default=None, max_length=255)
    emergencyContact: str | None = Field(default=None, max_length=255)
    email: str | None = Field(default=None, max_length=254)  # Ignored server-side; email cannot be spoofed
    photoURL: str | None = Field(default=None, max_length=7_000_000)

    @field_validator("age")
    @classmethod
    def parse_age(cls, v: int | str | None) -> int | None:
        if v is None or v == "":
            return None
        parsed = int(v) if isinstance(v, str) else v
        if parsed < 1 or parsed > 130:
            raise ValueError("Age must be between 1 and 130.")
        return parsed

    @field_validator("phone")
    @classmethod
    def check_phone(cls, v: str | None) -> str | None:
        return validate_phone(v)

    @field_validator("photoURL")
    @classmethod
    def check_photo(cls, v: str | None) -> str | None:
        if v is None or v == "":
            return None
        if not _PHOTO_DATA_URL_RE.match(v):
            raise ValueError("Profile photo must be a valid base64 JPEG, PNG, WebP, or GIF image.")
        return v


class HealthProfileUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    height: str | None = Field(default=None, max_length=64)
    weight: str | None = Field(default=None, max_length=64)
    bloodType: str | None = Field(default=None, max_length=16)
    heartRate: str | None = Field(default=None, max_length=64)
    bloodPressure: str | None = Field(default=None, max_length=64)
    bmi: str | None = Field(default=None, max_length=32)
    allergies: str | list[str] | None = None
    medications: str | list[str] | None = None
    conditions: str | list[str] | None = None
    name: str | None = Field(default=None, max_length=120)
    email: str | None = Field(default=None, max_length=254)
    dob: str | None = Field(default=None, max_length=32)
    gender: str | None = Field(default=None, max_length=64)
    emergencyName: str | None = Field(default=None, max_length=120)
    emergencyPhone: str | None = Field(default=None, max_length=64)
    emergencyRelation: str | None = Field(default=None, max_length=64)


class NotificationSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    healthReminders: bool | None = None
    appointmentAlerts: bool | None = None
    medicationReminders: bool | None = None


class PrivacySettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    profileVisibility: Literal["public", "private", "friends"] | None = None
    dataSharing: bool | None = None


class SettingsUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    notifications: NotificationSettings | None = None
    privacy: PrivacySettings | None = None


class ActivityCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: str = Field(..., min_length=1, max_length=100)
    title: str = Field(..., min_length=1, max_length=200)
    description: str = Field(default="", max_length=500)


class ConsentGrantRequest(BaseModel):
    doctor_id: UUID
    scope: str = Field(default="FULL_READ", max_length=100)


class AdminRoleUpdateRequest(BaseModel):
    role: UserRole


class ConsentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    patient_id: UUID
    doctor_id: UUID
    scope: str
    is_active: bool
    granted_at: datetime
    revoked_at: datetime | None = None
