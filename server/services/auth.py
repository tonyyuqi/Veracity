"""
Authentication service — registration, login, OTP.
"""

import base64
import binascii
import logging
import os
import urllib.parse

from cryptography.hazmat.primitives.kdf.argon2 import Argon2id
from cryptography.exceptions import InvalidKey
from fastapi import HTTPException

from config import cfg
from database import get_session
from models import User
from schemas import RegisterRequest, RegisterResponse

logger = logging.getLogger(__name__)


def _make_kdf(salt: bytes) -> Argon2id:
    """Create an Argon2id KDF instance with config-driven parameters."""
    return Argon2id(
        salt=salt,
        length=cfg.argon2.hash_len,
        iterations=cfg.argon2.iterations,
        lanes=cfg.argon2.lanes,
        memory_cost=cfg.argon2.memory_cost,
    )


def hash_password(password: str) -> str:
    """
    Hash a password with Argon2id.
    Returns a string "salt_b64$hash_b64" for storage in a single DB column.
    """
    salt = os.urandom(cfg.argon2.salt_len)
    derived = _make_kdf(salt).derive(password.encode())
    return base64.b64encode(salt).decode() + "$" + base64.b64encode(derived).decode()


def verify_password(password: str, stored: str) -> bool:
    """
    Verify password against stored "salt_b64$hash_b64" string.
    Returns True if valid, False otherwise.
    """
    try:
        salt_b64, hash_b64 = stored.split("$")
        salt = base64.b64decode(salt_b64)
        expected = base64.b64decode(hash_b64)
        _make_kdf(salt).verify(password.encode(), expected)
        return True
    except InvalidKey:
        return False
    except (ValueError, TypeError, binascii.Error):
        # Stored hashes may be malformed or corrupted.
        # Treat bad auth data as a failed login.
        # Do not let parsing errors become server errors.
        logger.warning("Malformed password hash encountered during verification")
        return False


def generate_otp_secret() -> bytes:
    """Generate a 20-byte random secret for TOTP."""
    return os.urandom(20)


def make_otp_uri(secret: bytes, username: str) -> str:
    """
    Build otpauth:// URI for MFA auth app setup.
    Example: otpauth://totp/Veracity:alice?secret=JBSWY3DP...&issuer=Veracity
    """
    secret_b32 = base64.b32encode(secret).decode()
    label = urllib.parse.quote(f"{cfg.app.name}:{username}")
    issuer = urllib.parse.quote(cfg.app.name)
    return f"otpauth://totp/{label}?secret={secret_b32}&issuer={issuer}"


def register_user(req: RegisterRequest) -> RegisterResponse:
    # Pre-check: reject known duplicates before expensive Argon2 work.
    # The unique constraint on users.username is still the final safety net for races.
    with get_session() as session:
        if session.query(User).filter_by(username=req.username).first():
            raise HTTPException(status_code=409, detail="Username already taken")

    password_hash = hash_password(req.password.get_secret_value())
    otp_secret = generate_otp_secret()

    with get_session() as session:
        user = User(
            username=req.username,
            password_hash=password_hash,
            otp_secret=base64.b64encode(otp_secret).decode(),
        )
        session.add(user)
        # flush so SQLAlchemy assigns DB-side values first.
        session.flush()

        # Commit expires ORM attributes.
        # get_session() then closes the session.
        # Save the id now for the response outside `with`
        user_id = user.id

    return RegisterResponse(
        user_id=user_id,
        otp_uri=make_otp_uri(otp_secret, req.username),
    )
