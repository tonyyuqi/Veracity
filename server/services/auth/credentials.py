"""
Credential primitives for auth.

This module is agnostic to database, HTTP, etc.
This module handles only credential-related primitives:
- Hashing a password
- Verifying a password
- Generating a TOTP secret
- Generating OTP MFA URI from TOTP secret
- Verifying TOTP codes

It is completely dumb about our application logic, and that is by design.
This gives us clean separation. Future maintainance should NOT pollute this 
module with application-specific logic. 
"""

import base64
import binascii
from datetime import datetime, timezone
import hashlib
import hmac
import logging
import os
import urllib.parse

from cryptography.exceptions import InvalidKey
from cryptography.hazmat.primitives.kdf.argon2 import Argon2id

from config import cfg

logger = logging.getLogger(__name__)


def _make_kdf(salt: bytes) -> Argon2id:
    return Argon2id(
        salt=salt,
        length=cfg.argon2.hash_len,
        iterations=cfg.argon2.iterations,
        lanes=cfg.argon2.lanes,
        memory_cost=cfg.argon2.memory_cost,
    )


def hash_password(password: str) -> str:
    salt = os.urandom(cfg.argon2.salt_len)
    derived = _make_kdf(salt).derive(password.encode())
    return base64.b64encode(salt).decode() + "$" + base64.b64encode(derived).decode()


def verify_password(password: str, stored: str) -> bool:
    try:
        salt_b64, hash_b64 = stored.split("$")
        salt = base64.b64decode(salt_b64)
        expected = base64.b64decode(hash_b64)
        _make_kdf(salt).verify(password.encode(), expected)
        return True
    except InvalidKey:
        return False
    except (ValueError, TypeError, binascii.Error):
        logger.warning("Malformed password hash encountered during verification")
        return False


def generate_otp_secret() -> bytes:
    return os.urandom(20)


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _totp_counter(at_time: int) -> int:
    return at_time // cfg.auth.totp_period_seconds


def _hotp_value(secret: bytes, counter: int) -> int:
    mac = hmac.new(secret, counter.to_bytes(8, "big"), hashlib.sha1).digest()
    offset = mac[-1] & 0x0F
    truncated = int.from_bytes(mac[offset : offset + 4], "big") & 0x7FFFFFFF
    return truncated % (10**cfg.auth.totp_digits)


def verify_totp(code: str, secret_b64: str, at_time: int | None = None) -> bool:
    try:
        secret = base64.b64decode(secret_b64, validate=True)
    except (ValueError, TypeError, binascii.Error):
        logger.warning("Malformed OTP secret encountered during verification")
        return False

    now = int(at_time if at_time is not None else _now_utc().timestamp())
    counter = _totp_counter(now)
    width = cfg.auth.totp_window_steps
    for step in range(-width, width + 1):
        if counter + step < 0:
            continue
        candidate = _hotp_value(secret, counter + step)
        if f"{candidate:0{cfg.auth.totp_digits}d}" == code:
            return True
    return False


def make_otp_uri(secret: bytes, username: str) -> str:
    secret_b32 = base64.b32encode(secret).decode()
    label = urllib.parse.quote(f"{cfg.app.name}:{username}")
    issuer = urllib.parse.quote(cfg.app.name)
    return f"otpauth://totp/{label}?secret={secret_b32}&issuer={issuer}"
