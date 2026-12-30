"""User, profile, health data, doctor-patient consent, and activity ORM models.

For beginners:
These classes map directly to PostgreSQL tables inside Neon:
- ``users``: Core account credentials, profile fields, role, and lockout status.
- ``patient_health_profiles``: 1-to-1 medical profile linked by ``user_id`` FK.
- ``user_activities``: 1-to-many timeline events shown in the Profile page.
- ``doctor_patient_consents``: Explicit opt-in permission for a DOCTOR to read a PATIENT's data.
"""

from __future__ import annotations

import enum
from datetime import datetime, timezone
from uuid import UUID, uuid4

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class UserRole(str, enum.Enum):
    PATIENT = "PATIENT"
    DOCTOR = "DOCTOR"
    ADMIN = "ADMIN"


class User(Base):
    """Primary user account model stored in Neon PostgreSQL."""

    __tablename__ = "users"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    email: Mapped[str] = mapped_column(String(254), unique=True, nullable=False, index=True)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    age: Mapped[int | None] = mapped_column(Integer, nullable=True)
    gender: Mapped[str | None] = mapped_column(String(64), nullable=True)
    location: Mapped[str | None] = mapped_column(String(255), nullable=True)
    emergency_contact: Mapped[str | None] = mapped_column(String(255), nullable=True)
    photo_url: Mapped[str | None] = mapped_column(Text, nullable=True)

    role: Mapped[UserRole] = mapped_column(
        Enum(UserRole, name="user_role_enum", native_enum=False, length=20),
        default=UserRole.PATIENT,
        nullable=False,
        index=True,
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_email_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    failed_login_attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # Privacy & notification preferences (matches existing HALO frontend settings structure)
    settings_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    health_profile: Mapped[PatientHealthProfile | None] = relationship(
        back_populates="user",
        uselist=False,
        cascade="all, delete-orphan",
    )
    activities: Mapped[list[UserActivity]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
        order_by="UserActivity.created_at.desc()",
    )
    refresh_sessions: Mapped[list["RefreshTokenSession"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )
    medical_reports: Mapped[list["MedicalReport"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )
    conversations: Mapped[list["AIConversation"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )


class PatientHealthProfile(Base):
    """Structured health profile preserving all fields used by HALO Health & Profile pages."""

    __tablename__ = "patient_health_profiles"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False, index=True
    )

    height: Mapped[str | None] = mapped_column(String(64), nullable=True)
    weight: Mapped[str | None] = mapped_column(String(64), nullable=True)
    blood_type: Mapped[str | None] = mapped_column(String(16), nullable=True)
    heart_rate: Mapped[str | None] = mapped_column(String(64), nullable=True)
    blood_pressure: Mapped[str | None] = mapped_column(String(64), nullable=True)
    bmi: Mapped[str | None] = mapped_column(String(32), nullable=True)
    dob: Mapped[str | None] = mapped_column(String(32), nullable=True)
    gender: Mapped[str | None] = mapped_column(String(64), nullable=True)

    allergies: Mapped[str | list | None] = mapped_column(JSON, nullable=True)
    medications: Mapped[str | list | None] = mapped_column(JSON, nullable=True)
    conditions: Mapped[str | list | None] = mapped_column(JSON, nullable=True)

    emergency_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    emergency_phone: Mapped[str | None] = mapped_column(String(64), nullable=True)
    emergency_relation: Mapped[str | None] = mapped_column(String(64), nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    user: Mapped[User] = relationship(back_populates="health_profile")


class UserActivity(Base):
    """User activity timeline entries."""

    __tablename__ = "user_activities"
    __table_args__ = (Index("ix_user_activities_user_created", "user_id", "created_at"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    activity_type: Mapped[str] = mapped_column(String(100), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    user: Mapped[User] = relationship(back_populates="activities")


class DoctorPatientConsent(Base):
    """Explicit consent record allowing a DOCTOR to access a specific PATIENT's medical data."""

    __tablename__ = "doctor_patient_consents"
    __table_args__ = (
        UniqueConstraint("patient_id", "doctor_id", name="uq_patient_doctor_consent"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    patient_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    doctor_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    scope: Mapped[str] = mapped_column(String(100), nullable=False, default="FULL_READ")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    granted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
