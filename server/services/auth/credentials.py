"""
Credential primitives for auth.

This module knows only how to:
- hash a password for storage
- verify a password against stored hash
- generate a TOTP secret
- generate an MFA provisioning URI
- verify a TOTP code

It is deliberately ignorant of database state, HTTP requests, sessions,
and application-specific flows.
"""

import base64
import binascii
import logging
import os
import time

from cryptography.exceptions import InvalidKey
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.argon2 import Argon2id
from cryptography.hazmat.primitives.twofactor import InvalidToken
from cryptography.hazmat.primitives.twofactor.totp import TOTP

from config import cfg

logger = logging.getLogger(__name__)


def generate_otp_secret() -> bytes:
    return os.urandom(20)


def hash_password(password: str) -> str:
    return Argon2id(
        salt=os.urandom(cfg.argon2.salt_len),
        length=cfg.argon2.hash_len,
        iterations=cfg.argon2.iterations,
        lanes=cfg.argon2.lanes,
        memory_cost=cfg.argon2.memory_cost,
    ).derive_phc_encoded(password.encode())


def make_otp_uri(secret: bytes, username: str) -> str:
    return TOTP(
        key=secret,
        length=cfg.auth.totp_digits,
        algorithm=hashes.SHA1(),
        time_step=cfg.auth.totp_period_seconds,
    ).get_provisioning_uri(
        account_name=username,
        issuer=cfg.app.name,
    )




def verify_password(password: str, stored: str) -> bool:
    try:
        Argon2id.verify_phc_encoded(password.encode(), stored)
        return True
    except InvalidKey:
        return False


def verify_totp(code: str, secret_b64: str, at_time: int | None = None) -> bool:
    try:
        secret = base64.b64decode(secret_b64, validate=True)
    except (ValueError, TypeError, binascii.Error):
        logger.warning("Malformed OTP secret encountered during verification")
        return False

    totp = TOTP(
        key=secret,
        length=cfg.auth.totp_digits,
        algorithm=hashes.SHA1(),
        time_step=cfg.auth.totp_period_seconds,
    )
    now = int(at_time if at_time is not None else time.time())

    for step in range(-cfg.auth.totp_window_steps, cfg.auth.totp_window_steps + 1):
        candidate_time = now + step * cfg.auth.totp_period_seconds
        if candidate_time < 0:
            continue
        try:
            totp.verify(code.encode(), candidate_time)
            return True
        except InvalidToken:
            continue
    return False



