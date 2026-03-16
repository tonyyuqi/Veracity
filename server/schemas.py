"""
Pydantic schemas for API request/response validation.
"""

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator

USERNAME_PATTERN = r"^[a-zA-Z0-9_]+$"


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
    def canonicalize_username(cls, v: str) -> str:
        return v.lower()

    @field_validator("password")
    @classmethod
    def password_strength(cls, v: SecretStr) -> SecretStr:
        raw = v.get_secret_value()
        if not any(c.isalpha() for c in raw):
            raise ValueError("must contain at least one letter")
        if not any(c.isdigit() for c in raw):
            raise ValueError("must contain at least one digit")
        if not any(not c.isalnum() and not c.isspace() for c in raw):
            raise ValueError("must contain at least one symbol")
        return v


class RegisterResponse(BaseModel):
    user_id: str
    otp_uri: str  # otpauth://totp/...
