"""
Pydantic schemas for device prekey bundle APIs.
"""

import base64
import binascii
from datetime import datetime
import uuid

from pydantic import BaseModel, ConfigDict, Field, field_serializer, field_validator

from bundle import canonicalize_utc_datetime, format_canonical_utc

PREKEY_ID_LEN = 36
MAX_ONE_TIME_PREKEYS = 100


def _require_base64_length(value: str, expected_len: int) -> str:
    try:
        decoded = base64.b64decode(value, validate=True)
    except (ValueError, binascii.Error) as exc:
        raise ValueError("must be valid base64") from exc

    if len(decoded) != expected_len:
        raise ValueError(f"must decode to {expected_len} bytes")

    return value


def _require_canonical_uuid(value: str) -> str:
    try:
        parsed = uuid.UUID(value)
    except ValueError as exc:
        raise ValueError("must be a valid UUID") from exc

    if str(parsed) != value:
        raise ValueError("must be a canonical UUID")

    return value


class SignedPreKeyPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=PREKEY_ID_LEN, max_length=PREKEY_ID_LEN)
    public_key: str
    expires_at: datetime

    @field_validator("id")
    @classmethod
    def id_is_canonical_uuid(cls, value: str) -> str:
        return _require_canonical_uuid(value)

    @field_validator("public_key")
    @classmethod
    def public_key_is_x25519_base64(cls, value: str) -> str:
        return _require_base64_length(value, 32)

    @field_validator("expires_at")
    @classmethod
    def expires_at_is_timezone_aware_utc(cls, value: datetime) -> datetime:
        return canonicalize_utc_datetime(value)

    @field_serializer("expires_at")
    def serialize_expires_at(self, value: datetime) -> str:
        return format_canonical_utc(value)


class OneTimePreKeyPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=PREKEY_ID_LEN, max_length=PREKEY_ID_LEN)
    public_key: str

    @field_validator("id")
    @classmethod
    def id_is_canonical_uuid(cls, value: str) -> str:
        return _require_canonical_uuid(value)

    @field_validator("public_key")
    @classmethod
    def public_key_is_x25519_base64(cls, value: str) -> str:
        return _require_base64_length(value, 32)


def _require_distinct_prekeys(values: list[OneTimePreKeyPayload]) -> list[OneTimePreKeyPayload]:
    ids = [value.id for value in values]
    if len(set(ids)) != len(ids):
        raise ValueError("prekey ids must be distinct")

    public_keys = [value.public_key for value in values]
    if len(set(public_keys)) != len(public_keys):
        raise ValueError("prekey public keys must be distinct")

    return values


class PrekeyBundleRegistrationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    identity_signing_key: str
    identity_dh_key: str
    signed_prekey: SignedPreKeyPayload
    bundle_signature: str
    one_time_prekeys: list[OneTimePreKeyPayload] = Field(
        min_length=1,
        max_length=MAX_ONE_TIME_PREKEYS,
    )

    @field_validator("identity_signing_key", "identity_dh_key")
    @classmethod
    def identity_key_is_base64_32_bytes(cls, value: str) -> str:
        return _require_base64_length(value, 32)

    @field_validator("bundle_signature")
    @classmethod
    def bundle_signature_is_64_bytes_base64(cls, value: str) -> str:
        return _require_base64_length(value, 64)

    @field_validator("one_time_prekeys")
    @classmethod
    def one_time_prekeys_are_distinct(cls, values: list[OneTimePreKeyPayload]) -> list[OneTimePreKeyPayload]:
        return _require_distinct_prekeys(values)


class PrekeyBundleRegistrationResponse(BaseModel):
    device_id: str


class SignedPreKeyReplacementRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    signed_prekey: SignedPreKeyPayload
    bundle_signature: str

    @field_validator("bundle_signature")
    @classmethod
    def bundle_signature_is_64_bytes_base64(cls, value: str) -> str:
        return _require_base64_length(value, 64)


class OneTimePreKeyUploadRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    one_time_prekeys: list[OneTimePreKeyPayload] = Field(
        min_length=1,
        max_length=MAX_ONE_TIME_PREKEYS,
    )

    @field_validator("one_time_prekeys")
    @classmethod
    def one_time_prekeys_are_distinct(cls, values: list[OneTimePreKeyPayload]) -> list[OneTimePreKeyPayload]:
        return _require_distinct_prekeys(values)


class OneTimePreKeyUploadResponse(BaseModel):
    uploaded: int


class PrekeyBundleClaimResponse(BaseModel):
    device_id: str
    identity_signing_key: str
    identity_dh_key: str
    signed_prekey: SignedPreKeyPayload
    bundle_signature: str
    one_time_prekey: OneTimePreKeyPayload | None = None

    @field_validator("identity_signing_key", "identity_dh_key")
    @classmethod
    def identity_key_is_base64_32_bytes(cls, value: str) -> str:
        return _require_base64_length(value, 32)

    @field_validator("bundle_signature")
    @classmethod
    def bundle_signature_is_64_bytes_base64(cls, value: str) -> str:
        return _require_base64_length(value, 64)
