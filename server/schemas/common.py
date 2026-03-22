import base64
import binascii
import uuid

USERNAME_PATTERN = r"^[a-z0-9_]+$"


def require_base64_length(value: str, expected_len: int) -> str:
    try:
        decoded = base64.b64decode(value, validate=True)
    except (ValueError, binascii.Error) as exc:
        raise ValueError("must be valid base64") from exc

    if len(decoded) != expected_len:
        raise ValueError(f"must decode to {expected_len} bytes")

    return value


def require_canonical_uuid(value: str) -> str:
    try:
        parsed = uuid.UUID(value)
    except ValueError as exc:
        raise ValueError("must be a valid UUID") from exc

    if str(parsed) != value:
        raise ValueError("must be a canonical UUID")

    return value
