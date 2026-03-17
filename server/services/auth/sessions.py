"""
Session bearer-token for auth.

We implement bearer tokens as opaque random secrets:
- Client receives raw token once.
- Server persistently stores a SHA-256 hash + expiry/revoke timestamp
- Client sends raw token during auth. Server looks it up in storage
"""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import hashlib
import secrets

from fastapi import HTTPException
from sqlalchemy.orm import Session as OrmSession

from config import cfg
from database import get_session
from models import Session


@dataclass(frozen=True)
class AuthenticatedSession:
    user_id: str
    username: str
    session_id: str


def _unauthorized() -> HTTPException:
    return HTTPException(status_code=401, detail="Unauthorized")


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _require_active_session(db_session: OrmSession, token: str, now: datetime) -> Session:
    auth_session = db_session.query(Session).filter_by(token_hash=hash_token(token)).one_or_none()
    if auth_session is None:
        raise _unauthorized()

    expires_at = _utc(auth_session.expires_at)
    revoked_at = _utc(auth_session.revoked_at) if auth_session.revoked_at is not None else None
    if revoked_at is not None or expires_at <= now:
        raise _unauthorized()

    return auth_session


def create_session(user_id: str) -> tuple[str, datetime]:
    token = secrets.token_urlsafe(cfg.auth.token_bytes)
    token_hash = hash_token(token)
    created_at = _now_utc()
    expires_at = created_at + timedelta(seconds=cfg.auth.session_ttl_seconds)

    with get_session() as session:
        session.add(
            Session(
                user_id=user_id,
                token_hash=token_hash,
                created_at=created_at,
                expires_at=expires_at,
                last_used_at=created_at,
            )
        )

    return token, expires_at


def check_session_token(token: str) -> AuthenticatedSession:
    now = _now_utc()

    with get_session() as db_session:
        auth_session = _require_active_session(db_session, token, now)
        auth_session.last_used_at = now
        return AuthenticatedSession(
            user_id=auth_session.user.id,
            username=auth_session.user.username,
            session_id=auth_session.id,
        )


def revoke_session_token(token: str) -> None:
    now = _now_utc()

    with get_session() as db_session:
        auth_session = _require_active_session(db_session, token, now)
        auth_session.last_used_at = now
        auth_session.revoked_at = now
