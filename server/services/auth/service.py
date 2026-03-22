"""
Main service layer for auth. Contains high-level APIs.

This module wires together many modules:
- user lookup,
- credential verification,
- login throttling (rate limiting)
- session creation. 
"""

import base64

from fastapi import HTTPException

from database import get_session
from models import User
from schemas.auth import LoginRequest, LoginResponse, RegisterRequest, RegisterResponse

from .credentials import (
    generate_otp_secret,
    hash_password,
    make_otp_uri,
    verify_password,
    verify_totp,
)
from .rate_limit import login_rate_limiter, register_rate_limiter
from .sessions import create_session


def _invalid_credentials() -> HTTPException:
    return HTTPException(status_code=401, detail="Invalid credentials")


def _too_many_requests() -> HTTPException:
    return HTTPException(status_code=429, detail="Too many attempts")


def _register_limit_key(client_ip: str | None) -> tuple[str, str]:
    return client_ip or "", ""


def _login_limit_key(username: str, client_ip: str | None) -> tuple[str, str]:
    return username, client_ip or ""


def _check_register_rate_limit(key: tuple[str, str]) -> None:
    if register_rate_limiter.is_limited(key):
        raise _too_many_requests()


def _check_login_rate_limit(key: tuple[str, str]) -> None:
    if login_rate_limiter.is_limited(key):
        raise HTTPException(status_code=429, detail="Too many login attempts")


def register_user(req: RegisterRequest, client_ip: str | None) -> RegisterResponse:
    key = _register_limit_key(client_ip)
    _check_register_rate_limit(key)
    register_rate_limiter.record_attempt(key)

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
        session.flush()
        user_id = user.id

    return RegisterResponse(
        user_id=user_id,
        otp_uri=make_otp_uri(otp_secret, req.username),
    )


def login_user(req: LoginRequest, client_ip: str | None) -> LoginResponse:
    key = _login_limit_key(req.username, client_ip)
    _check_login_rate_limit(key)

    with get_session() as session:
        user = session.query(User).filter_by(username=req.username).first()
        if user is None:
            login_rate_limiter.record_attempt(key)
            raise _invalid_credentials()

        user_id = user.id
        username = user.username
        password_hash = user.password_hash
        otp_secret = user.otp_secret

    if not verify_password(req.password.get_secret_value(), password_hash):
        login_rate_limiter.record_attempt(key)
        raise _invalid_credentials()

    if not verify_totp(req.otp, otp_secret):
        login_rate_limiter.record_attempt(key)
        raise _invalid_credentials()

    login_rate_limiter.clear(key)
    token, expires_at, session_id = create_session(user_id)
    return LoginResponse(
        access_token=token,
        token_type="bearer",
        expires_at=expires_at,
        user_id=user_id,
        username=username,
        session_id=session_id,
        device_id=None,
    )
