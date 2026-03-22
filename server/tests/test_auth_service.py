import base64
from datetime import datetime, timedelta, timezone

import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.twofactor.totp import TOTP
from fastapi import HTTPException

from config import cfg
from conftest import FIXED_TIMESTAMP
from database import get_session
from models import Session, User
from schemas.auth import LoginRequest
from services.auth.credentials import generate_otp_secret, hash_password, verify_totp
from services.auth.service import login_user
from services.auth.sessions import check_session_token, hash_token, revoke_session_token


def _store_user(username: str, password_hash: str, otp_secret: str) -> str:
    with get_session() as session:
        user = User(
            username=username,
            password_hash=password_hash,
            otp_secret=otp_secret,
        )
        session.add(user)
        session.flush()
        return user.id


def _valid_otp(secret_b64: str) -> str:
    secret = base64.b64decode(secret_b64)
    return TOTP(
        key=secret,
        length=cfg.auth.totp_digits,
        algorithm=hashes.SHA1(),
        time_step=cfg.auth.totp_period_seconds,
    ).generate(FIXED_TIMESTAMP).decode()


def test_login_user_rejects_malformed_password_hash(test_db):
    secret_b64 = base64.b64encode(generate_otp_secret()).decode()
    _store_user("alice", "not-a-valid-hash", secret_b64)

    req = LoginRequest(username="alice", password="Password1!", otp=_valid_otp(secret_b64))

    with pytest.raises(HTTPException) as exc_info:
        login_user(req, client_ip="127.0.0.1")

    assert exc_info.value.status_code == 401
    assert exc_info.value.detail == "Invalid credentials"


def test_login_user_rejects_malformed_otp_secret(test_db):
    password_hash = hash_password("Password1!")
    _store_user("alice", password_hash, "%%bad%%")

    req = LoginRequest(username="alice", password="Password1!", otp="123456")

    with pytest.raises(HTTPException) as exc_info:
        login_user(req, client_ip="127.0.0.1")

    assert exc_info.value.status_code == 401
    assert exc_info.value.detail == "Invalid credentials"


def test_check_session_token_rejects_expired_and_revoked_sessions(test_db):
    password_hash = hash_password("Password1!")
    otp_secret = base64.b64encode(generate_otp_secret()).decode()
    user_id = _store_user("alice", password_hash, otp_secret)

    expired_token = "expired-token"
    revoked_token = "revoked-token"
    valid_token = "valid-token"
    now = datetime.now(timezone.utc)

    with get_session() as session:
        session.add_all(
            [
                Session(
                    user_id=user_id,
                    token_hash=hash_token(expired_token),
                    created_at=now - timedelta(hours=2),
                    expires_at=now - timedelta(minutes=1),
                    last_used_at=now - timedelta(hours=1),
                ),
                Session(
                    user_id=user_id,
                    token_hash=hash_token(revoked_token),
                    created_at=now - timedelta(hours=2),
                    expires_at=now + timedelta(hours=1),
                    revoked_at=now - timedelta(minutes=1),
                    last_used_at=now - timedelta(hours=1),
                ),
                Session(
                    user_id=user_id,
                    token_hash=hash_token(valid_token),
                    created_at=now - timedelta(hours=2),
                    expires_at=now + timedelta(hours=1),
                    last_used_at=now - timedelta(hours=1),
                ),
            ]
        )

    with pytest.raises(HTTPException) as expired_exc:
        check_session_token(expired_token)
    assert expired_exc.value.status_code == 401

    with pytest.raises(HTTPException) as revoked_exc:
        check_session_token(revoked_token)
    assert revoked_exc.value.status_code == 401

    authenticated = check_session_token(valid_token)
    assert authenticated.user_id == user_id
    assert authenticated.username == "alice"
    assert authenticated.device_id is None

    with get_session() as session:
        valid_session = session.query(Session).filter_by(token_hash=hash_token(valid_token)).one()
        last_used_at = valid_session.last_used_at
        if last_used_at.tzinfo is None:
            last_used_at = last_used_at.replace(tzinfo=timezone.utc)
        assert last_used_at > now - timedelta(minutes=1)


def test_revoke_session_token_marks_session_revoked(test_db):
    password_hash = hash_password("Password1!")
    otp_secret = base64.b64encode(generate_otp_secret()).decode()
    user_id = _store_user("alice", password_hash, otp_secret)
    active_token = "active-token"
    now = datetime.now(timezone.utc)

    with get_session() as session:
        session.add(
            Session(
                user_id=user_id,
                token_hash=hash_token(active_token),
                created_at=now - timedelta(hours=1),
                expires_at=now + timedelta(hours=1),
                last_used_at=now - timedelta(minutes=5),
            )
        )

    revoke_session_token(active_token)

    with get_session() as session:
        revoked_session = session.query(Session).filter_by(token_hash=hash_token(active_token)).one()
        assert revoked_session.revoked_at is not None
        last_used_at = revoked_session.last_used_at
        revoked_at = revoked_session.revoked_at
        if last_used_at.tzinfo is None:
            last_used_at = last_used_at.replace(tzinfo=timezone.utc)
        if revoked_at.tzinfo is None:
            revoked_at = revoked_at.replace(tzinfo=timezone.utc)
        assert last_used_at == revoked_at

    with pytest.raises(HTTPException) as revoked_exc:
        check_session_token(active_token)
    assert revoked_exc.value.status_code == 401


def test_verify_totp_accepts_registration_secret_format(test_db):
    secret = generate_otp_secret()
    secret_b64 = base64.b64encode(secret).decode()
    code = TOTP(
        key=secret,
        length=cfg.auth.totp_digits,
        algorithm=hashes.SHA1(),
        time_step=cfg.auth.totp_period_seconds,
    ).generate(FIXED_TIMESTAMP).decode()

    assert verify_totp(code, secret_b64, at_time=FIXED_TIMESTAMP)
