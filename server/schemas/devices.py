"""
Pydantic schemas for device and prekey APIs.
"""

import base64
import binascii

from pydantic import BaseModel, ConfigDict, Field, field_validator


def _require_base64_length(value: str, expected_len: int) -> str:
    try:
        decoded = base64.b64decode(value, validate=True)
    except (ValueError, binascii.Error) as exc:
        raise ValueError("must be valid base64") from exc

    if len(decoded) != expected_len:
        raise ValueError(f"must decode to {expected_len} bytes")

    return value


class DeviceRegistrationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ik_pub: str
    spk_pub: str
    spk_sig: str
    opk_pubs: list[str] = Field(min_length=1)

    @field_validator("ik_pub", "spk_pub")
    @classmethod
    def public_key_is_x25519_base64(cls, value: str) -> str:
        return _require_base64_length(value, 32)

    @field_validator("spk_sig")
    @classmethod
    def signature_is_64_bytes_base64(cls, value: str) -> str:
        return _require_base64_length(value, 64)

    @field_validator("opk_pubs")
    @classmethod
    def onetime_prekeys_are_distinct_x25519_keys(cls, values: list[str]) -> list[str]:
        for value in values:
            _require_base64_length(value, 32)

        if len(set(values)) != len(values):
            raise ValueError("must not contain duplicates")

        return values


class DeviceRegistrationResponse(BaseModel):
    device_id: str


class SignedPreKeyRotationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    spk_pub: str
    spk_sig: str

    @field_validator("spk_pub")
    @classmethod
    def public_key_is_x25519_base64(cls, value: str) -> str:
        return _require_base64_length(value, 32)

    @field_validator("spk_sig")
    @classmethod
    def signature_is_64_bytes_base64(cls, value: str) -> str:
        return _require_base64_length(value, 64)


class OneTimePrekeyUploadRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    opk_pubs: list[str] = Field(min_length=1)

    @field_validator("opk_pubs")
    @classmethod
    def onetime_prekeys_are_distinct_x25519_keys(cls, values: list[str]) -> list[str]:
        for value in values:
            _require_base64_length(value, 32)

        if len(set(values)) != len(values):
            raise ValueError("must not contain duplicates")

        return values


class OneTimePrekeyUploadResponse(BaseModel):
    uploaded: int


class KeyBundleResponse(BaseModel):
    device_id: str
    ik_pub: str
    spk_id: str
    spk_pub: str
    spk_sig: str
    opk_id: str | None = None
    opk_pub: str | None = None
