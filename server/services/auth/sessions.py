"""
Session bearer-token lifecycle and device binding.

Bearer tokens are opaque random secrets:
- Client receives the raw token once at login.
- Server stores only a SHA-256 hash, plus expiry/revoke timestamps.
- On each request the client sends the raw token; the server hashes it
  and looks up the matching session record.

Architecture note — transaction boundaries
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Most public functions here manage their own transaction via get_session().
The one deliberate exception is activate_device_session(), which accepts
an external ORM session so callers can compose it into a larger atomic
operation (e.g. register_prekey_bundle creates a device, stores prekeys,
and binds the session all in one transaction).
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
from models import Device, Session, User


@dataclass(frozen=True)
class AuthenticatedSession:
    """Identity extracted from a valid bearer token.

    Returned by check_session_token() and used as a FastAPI dependency
    for routes that only need "is the user logged in?".

    device_id is None until the session is explicitly bound to a device
    (via PUT /auth/session/device or POST /devices/prekey-bundles).
    """

    user_id: str
    username: str
    # session_id names the persisted server-side session record.
    # It is NOT a second credential — the bearer token is the only secret.
    # session_id exists because the bind signature (PV-SESSION-BIND)
    # includes it: PV-SESSION-BIND\0<session_id>\0<username>\0<device_id>.
    # Without session_id, the signature would be identical across every
    # session the user ever creates, allowing cross-session replay.
    session_id: str
    device_id: str | None


@dataclass(frozen=True)
class AuthenticatedDeviceSession:
    """Stronger guarantee: user is logged in AND bound to an active device.

    Returned by require_device_session(). Used as a FastAPI dependency for
    routes that operate on device key material (SPK rotation, OPK upload,
    prekey bundle claim).
    """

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
    user = db_session.query(User).filter_by(id=user_id).one_or_none()
    if user is None or user.active_device_id != device_id:
        raise _active_device_not_found()
    device = db_session.query(Device).filter_by(id=device_id, user_id=user_id).one_or_none()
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
    """Create a new session and return (raw_token, expires_at, session_id).

    The raw token is shown to the client exactly once; the server stores
    only its SHA-256 hash.
    """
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
    """Validate a bearer token and return the authenticated identity.

    Raises 401 if the token is unknown, expired, or revoked.
    """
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
    """Mark a session as revoked (logout). Raises 401 if already invalid."""
    now = _now_utc()

    with get_session() as db_session:
        auth_session = _require_active_session(db_session, token, now)
        auth_session.last_used_at = now
        auth_session.revoked_at = now


def require_device_session(authenticated_session: AuthenticatedSession) -> AuthenticatedDeviceSession:
    """Promote an AuthenticatedSession to an AuthenticatedDeviceSession.

    This is the second tier of auth: the user must be logged in AND their
    session must be bound to the user's current active device (identified
    by User.active_device_id).

    Returns 409 if logged in but no device is bound yet.
    Returns 401 if the bound device is no longer the user's active device
    (e.g. user registered a new device from another session).
    """
    if authenticated_session.device_id is None:
        raise _active_device_session_required()

    with get_session() as db_session:
        user = db_session.query(User).filter_by(id=authenticated_session.user_id).one_or_none()
        if user is None or user.active_device_id != authenticated_session.device_id:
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
    """Bind a session to an existing active device (PUT /auth/session/device).

    This is the high-level entry point for *explicit* device binding, where
    the user already has a registered device and wants to attach a new login
    session to it.  Manages its own transaction.

    Preconditions enforced here (not in activate_device_session) because
    they are specific to this use case:
    - Ed25519 bind signature must be valid (proves device private key ownership).
    - Idempotent: re-binding to the same device just refreshes last_used_at.
    - Conflict: binding to a *different* device is rejected (409).

    For device *registration* (POST /devices/prekey-bundles), the caller
    creates the device and calls activate_device_session() directly within
    its own transaction — it doesn't go through this function because the
    device is brand-new (no signature check needed, no conflict possible).
    """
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
            activate_device_session(
                db_session, session_record.id,
                session_record.user_id, device.id, now,
            )

        return AuthenticatedSession(
            user_id=session_record.user_id,
            username=session_record.user.username,
            session_id=session_record.id,
            device_id=session_record.device_id,
        )


def activate_device_session(
    db_session: OrmSession,
    session_id: str,
    user_id: str,
    device_id: str,
    now: datetime,
) -> None:
    """Bind a session to a device and revoke all other sessions for the user.

    This is the shared state-transition kernel used by both flows that
    establish a device session:

        1. Explicit bind (PUT /auth/session/device)
           → bind_session_to_device() handles preconditions, then delegates here.
        2. Device registration (POST /devices/prekey-bundles)
           → register_prekey_bundle() calls this directly within its own
             transaction, alongside device creation and prekey storage.

    Why this function takes a db_session instead of managing its own:
    Flow 2 must create a device, store prekeys, bind the session, and revoke
    other sessions *atomically* — all in one transaction.  If this function
    opened its own transaction, the device creation and session bind would
    be in separate transactions and could diverge on failure.  By accepting
    an external db_session, callers can compose this into any transaction
    they own.
    """
    session_record = _require_active_session_record(db_session, session_id, user_id, now)
    session_record.device_id = device_id
    session_record.last_used_at = now
    _revoke_other_sessions(db_session, user_id, session_id, now)
