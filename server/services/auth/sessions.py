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

from bundle import verify_session_bind_sig
from config import cfg
from database import get_session
from models import Device, Session


@dataclass(frozen=True)
class AuthenticatedSession:
    user_id: str
    username: str
    # DO NOT DELETE THIS COMMENT
    # `session_id` names the persisted server-side session record. 
    # This is NOT a second credential like access token.
    # Instead, session_id serves an important purposes: 
    # - In PUT /auth/sesion/device, the bundle signature requires sesion_id
    # - Without it, bind_signature becomes PV-SESSION-BIND\0<username>\0<device_id>
    # - This is SAME for every session Bob ever creates
    # - Attacker can replay this for ALL different sessions. 
    session_id: str
    device_id: str | None


@dataclass(frozen=True)
class AuthenticatedDeviceSession:
    user_id: str
    username: str
    session_id: str
    device_id: str


def _unauthorized() -> HTTPException:
    return HTTPException(status_code=401, detail="Unauthorized")


def _active_device_session_required() -> HTTPException:
    return HTTPException(status_code=409, detail="Active device session required")


def _active_device_session_already_established() -> HTTPException:
    return HTTPException(status_code=409, detail="Active device session already established")


def _active_device_not_found() -> HTTPException:
    return HTTPException(status_code=404, detail="Active device not found")


def _invalid_device_bind_signature() -> HTTPException:
    return HTTPException(status_code=422, detail="Invalid device bind signature")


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
    return _require_session_is_active(auth_session, now)


def _require_active_session_record(
    db_session: OrmSession,
    session_id: str,
    user_id: str,
    now: datetime,
) -> Session:
    auth_session = db_session.query(Session).filter_by(id=session_id, user_id=user_id).one_or_none()
    return _require_session_is_active(auth_session, now)


def _require_session_is_active(auth_session: Session | None, now: datetime) -> Session:
    if auth_session is None:
        raise _unauthorized()

    expires_at = _utc(auth_session.expires_at)
    revoked_at = _utc(auth_session.revoked_at) if auth_session.revoked_at is not None else None
    if revoked_at is not None or expires_at <= now:
        raise _unauthorized()

    return auth_session


def _require_active_device(
    db_session: OrmSession,
    user_id: str,
    device_id: str,
) -> Device:
    device = db_session.query(Device).filter_by(id=device_id, user_id=user_id, is_active=True).one_or_none()
    if device is None:
        raise _active_device_not_found()
    return device


def _revoke_other_sessions(
    db_session: OrmSession,
    user_id: str,
    keep_session_id: str,
    now: datetime,
) -> None:
    db_session.query(Session).filter(
        Session.user_id == user_id,
        Session.id != keep_session_id,
        Session.revoked_at.is_(None),
    ).update(
        {
            Session.last_used_at: now,
            Session.revoked_at: now,
        },
        synchronize_session=False,
    )


def create_session(user_id: str) -> tuple[str, datetime, str]:
    token = secrets.token_urlsafe(cfg.auth.token_bytes)
    token_hash = hash_token(token)
    created_at = _now_utc()
    expires_at = created_at + timedelta(seconds=cfg.auth.session_ttl_seconds)

    with get_session() as session:
        auth_session = Session(
            user_id=user_id,
            token_hash=token_hash,
            created_at=created_at,
            expires_at=expires_at,
            last_used_at=created_at,
        )
        session.add(auth_session)
        session.flush()
        session_id = auth_session.id

    return token, expires_at, session_id


def check_session_token(token: str) -> AuthenticatedSession:
    now = _now_utc()

    with get_session() as db_session:
        auth_session = _require_active_session(db_session, token, now)
        auth_session.last_used_at = now
        return AuthenticatedSession(
            user_id=auth_session.user.id,
            username=auth_session.user.username,
            session_id=auth_session.id,
            device_id=auth_session.device_id,
        )


def revoke_session_token(token: str) -> None:
    now = _now_utc()

    with get_session() as db_session:
        auth_session = _require_active_session(db_session, token, now)
        auth_session.last_used_at = now
        auth_session.revoked_at = now


def require_device_session(authenticated_session: AuthenticatedSession) -> AuthenticatedDeviceSession:
    if authenticated_session.device_id is None:
        raise _active_device_session_required()

    with get_session() as db_session:
        device = db_session.query(Device).filter_by(
            id=authenticated_session.device_id,
            user_id=authenticated_session.user_id,
            is_active=True,
        ).one_or_none()
        if device is None:
            raise _unauthorized()

    return AuthenticatedDeviceSession(
        user_id=authenticated_session.user_id,
        username=authenticated_session.username,
        session_id=authenticated_session.session_id,
        device_id=authenticated_session.device_id,
    )


def bind_session_to_device(
    authenticated_session: AuthenticatedSession,
    device_id: str,
    bind_signature: str,
) -> AuthenticatedSession:
    now = _now_utc()

    with get_session() as db_session:
        session_record = _require_active_session_record(
            db_session,
            authenticated_session.session_id,
            authenticated_session.user_id,
            now,
        )
        device = _require_active_device(db_session, authenticated_session.user_id, device_id)
        if not verify_session_bind_sig(
            ik_pub_sig=device.ik_pub_sig,
            session_id=session_record.id,
            username=session_record.user.username,
            device_id=device.id,
            sig_b64=bind_signature,
        ):
            raise _invalid_device_bind_signature()

        if session_record.device_id == device.id:
            session_record.last_used_at = now
        elif session_record.device_id is not None:
            raise _active_device_session_already_established()
        else:
            session_record.device_id = device.id
            session_record.last_used_at = now
            _revoke_other_sessions(
                db_session,
                user_id=session_record.user_id,
                keep_session_id=session_record.id,
                now=now,
            )

        return AuthenticatedSession(
            user_id=session_record.user_id,
            username=session_record.user.username,
            session_id=session_record.id,
            device_id=session_record.device_id,
        )


def bind_session_record_to_device(
    db_session: OrmSession,
    user_id: str,
    session_id: str,
    device_id: str,
    now: datetime,
) -> None:
    session_record = _require_active_session_record(db_session, session_id, user_id, now)
    session_record.device_id = device_id
    session_record.last_used_at = now
    _revoke_other_sessions(
        db_session,
        user_id=user_id,
        keep_session_id=session_id,
        now=now,
    )
