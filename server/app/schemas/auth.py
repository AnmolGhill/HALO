"""Authentication request and response schemas."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

from app.models.user import UserRole
from app.utils.validators import normalize_email, validate_phone, validate_strong_password


class UserSummary(BaseModel):
    """Public user payload returned by auth endpoints."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    uid: str
    email: EmailStr
    full_name: str
    displayName: str
    phone: str | None = None
    age: int | None = None
    role: UserRole
    is_email_verified: bool
    created_at: datetime
    metadata: dict[str, str]


class RegisterRequest(BaseModel):
    """Supports both snake_case and camelCase keys expected by React forms."""

    model_config = ConfigDict(populate_by_name=True, str_strip_whitespace=True)

    full_name: str = Field(..., alias="name", min_length=1, max_length=120)
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)
    confirm_password: str | None = Field(default=None, alias="confirmPassword")
    phone: str | None = Field(default=None, max_length=32)
    age: int | None = Field(default=None, ge=1, le=130)

    @field_validator("email", mode="before")
    @classmethod
    def norm_email(cls, v: str) -> str:
        return normalize_email(v) if isinstance(v, str) else v

    @field_validator("password")
    @classmethod
    def check_password_strength(cls, v: str) -> str:
        return validate_strong_password(v)

    @field_validator("phone")
    @classmethod
    def check_phone(cls, v: str | None) -> str | None:
        return validate_phone(v)

    @model_validator(mode="after")
    def passwords_match(self) -> RegisterRequest:
        if self.confirm_password is not None and self.password != self.confirm_password:
            raise ValueError("Passwords do not match.")
        return self


class RegisterResponse(BaseModel):
    """Returned after registration — NO session tokens until email OTP is verified."""

    success: bool = True
    requires_verification: bool = True
    email: EmailStr
    message: str
    email_sent: bool = True
    dev_otp: str | None = None


class VerifyOTPRequest(BaseModel):
    email: EmailStr
    otp: str = Field(..., pattern=r"^\d{6}$", description="6-digit verification code sent by email.")

    @field_validator("email", mode="before")
    @classmethod
    def norm_email(cls, v: str) -> str:
        return normalize_email(v) if isinstance(v, str) else v


class ResendOTPRequest(BaseModel):
    email: EmailStr

    @field_validator("email", mode="before")
    @classmethod
    def norm_email(cls, v: str) -> str:
        return normalize_email(v) if isinstance(v, str) else v


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=1, max_length=128)

    @field_validator("email", mode="before")
    @classmethod
    def norm_email(cls, v: str) -> str:
        return normalize_email(v) if isinstance(v, str) else v


class AuthTokenResponse(BaseModel):
    success: bool = True
    token: str
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    csrf_token: str
    user: UserSummary
    email_verification_required: bool = False


class VerifyEmailRequest(BaseModel):
    token: str = Field(..., min_length=16, max_length=256)


class ForgotPasswordRequest(BaseModel):
    email: EmailStr

    @field_validator("email", mode="before")
    @classmethod
    def norm_email(cls, v: str) -> str:
        return normalize_email(v) if isinstance(v, str) else v


class ResetPasswordRequest(BaseModel):
    token: str = Field(..., min_length=16, max_length=256)
    new_password: str = Field(..., min_length=8, max_length=128)
    confirm_password: str | None = None

    @field_validator("new_password")
    @classmethod
    def check_password_strength(cls, v: str) -> str:
        return validate_strong_password(v)

    @model_validator(mode="after")
    def passwords_match(self) -> ResetPasswordRequest:
        if self.confirm_password is not None and self.new_password != self.confirm_password:
            raise ValueError("Passwords do not match.")
        return self


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(..., min_length=1, max_length=128)
    new_password: str = Field(..., min_length=8, max_length=128)
    confirm_password: str | None = None

    @field_validator("new_password")
    @classmethod
    def check_password_strength(cls, v: str) -> str:
        return validate_strong_password(v)

    @model_validator(mode="after")
    def passwords_match(self) -> ChangePasswordRequest:
        if self.confirm_password is not None and self.new_password != self.confirm_password:
            raise ValueError("Passwords do not match.")
        return self


class MessageResponse(BaseModel):
    success: bool = True
    message: str
    dev_token: str | None = None


class RefreshSessionItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_agent: str | None
    ip_address: str | None
    created_at: datetime
    last_used_at: datetime | None
    expires_at: datetime
    is_revoked: bool
