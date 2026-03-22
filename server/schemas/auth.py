"""
Pydantic schemas for authentication APIs.
"""

from datetime import datetime

from config import cfg
from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator

from schemas.common import USERNAME_PATTERN, require_base64_length, require_canonical_uuid


class RegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: str = Field(
        min_length=3,
        max_length=20,
        pattern=USERNAME_PATTERN,
        description="Username must be alphanumeric, length: [3, 20]",
    )
    password: SecretStr = Field(
        min_length=8,
        max_length=128,
        description="Password must contain at least one letter, one digit, and one symbol, length: [8, 128]",
    )

    @field_validator("username")
    @classmethod
    def canonicalize_username(cls, value: str) -> str:
        return value.lower()

    @field_validator("password")
    @classmethod
    def password_strength(cls, value: SecretStr) -> SecretStr:
        raw = value.get_secret_value()
        if not any(char.isalpha() for char in raw):
            raise ValueError("must contain at least one letter")
        if not any(char.isdigit() for char in raw):
            raise ValueError("must contain at least one digit")
        if not any(not char.isalnum() and not char.isspace() for char in raw):
            raise ValueError("must contain at least one symbol")
        return value


class RegisterResponse(BaseModel):
    user_id: str
    otp_uri: str


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: str = Field(
        min_length=3,
        max_length=20,
        pattern=USERNAME_PATTERN,
        description="Username must be alphanumeric, length: [3, 20]",
    )
    password: SecretStr = Field(min_length=8, max_length=128)
    otp: str = Field(
        min_length=cfg.auth.totp_digits,
        max_length=cfg.auth.totp_digits,
        description=f"{cfg.auth.totp_digits}-digit TOTP code",
    )

    @field_validator("username")
    @classmethod
    def canonicalize_username(cls, value: str) -> str:
        return value.lower()

    @field_validator("otp")
    @classmethod
    def otp_digits_only(cls, value: str) -> str:
        if not value.isdigit():
            raise ValueError("must contain digits only")
        return value


class LoginResponse(BaseModel):
    access_token: str
    token_type: str
    expires_at: datetime
    user_id: str
    username: str
    session_id: str
    device_id: str | None = None


class SessionResponse(BaseModel):
    user_id: str
    username: str
    session_id: str
    device_id: str | None = None


class SessionDeviceBindRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    device_id: str = Field(min_length=36, max_length=36)
    bind_signature: str

    @field_validator("device_id")
    @classmethod
    def device_id_is_canonical_uuid(cls, value: str) -> str:
        return require_canonical_uuid(value)

    @field_validator("bind_signature")
    @classmethod
    def bind_signature_is_64_bytes_base64(cls, value: str) -> str:
        return require_base64_length(value, 64)
