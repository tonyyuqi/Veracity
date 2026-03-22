from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy import delete, select

from bundle import canonicalize_utc_datetime, verify_bundle_sig
from database import get_session
from models import Device, OneTimePrekey, SignedPreKey, User
from schemas.devices import (
    OneTimePreKeyPayload,
    OneTimePreKeyUploadRequest,
    OneTimePreKeyUploadResponse,
    PrekeyBundleClaimResponse,
    PrekeyBundleRegistrationRequest,
    PrekeyBundleRegistrationResponse,
    SignedPreKeyPayload,
    SignedPreKeyReplacementRequest,
)
from services.auth.sessions import activate_device_session

SIGNED_PREKEY_RETENTION = timedelta(days=7)


def _unauthorized() -> HTTPException:
    return HTTPException(status_code=401, detail="Unauthorized")


def _prekey_bundle_not_found() -> HTTPException:
    return HTTPException(status_code=404, detail="Key bundle not found")


def _invalid_bundle_signature() -> HTTPException:
    return HTTPException(status_code=422, detail="Invalid bundle signature")


def _signed_prekey_must_expire_in_future() -> HTTPException:
    return HTTPException(status_code=422, detail="Signed prekey must expire in the future")


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _require_active_device(session, user_id: str, device_id: str) -> Device:
    user = session.query(User).filter_by(id=user_id).one_or_none()
    if user is None or user.active_device_id != device_id:
        raise _unauthorized()
    device = session.query(Device).filter_by(id=device_id, user_id=user_id).one_or_none()
    if device is None:
        raise _unauthorized()
    return device


def _verify_bundle_signature(
    ik_pub_sig: str,
    username: str,
    ik_pub_dh: str,
    signed_prekey: SignedPreKeyPayload,
    sig_b64: str,
) -> None:
    if not verify_bundle_sig(
        ik_pub_sig=ik_pub_sig,
        username=username,
        ik_pub_dh=ik_pub_dh,
        spk_id=signed_prekey.id,
        spk_pub=signed_prekey.public_key,
        spk_exp=signed_prekey.expires_at,
        sig_b64=sig_b64,
    ):
        raise _invalid_bundle_signature()


def _require_future_signed_prekey(signed_prekey: SignedPreKeyPayload, now: datetime) -> None:
    if canonicalize_utc_datetime(signed_prekey.expires_at) <= now:
        raise _signed_prekey_must_expire_in_future()


def _store_one_time_prekeys(
    session,
    device_id: str,
    one_time_prekeys: list[OneTimePreKeyPayload],
) -> None:
    session.add_all(
        [
            OneTimePrekey(
                device_id=device_id,
                prekey_id=prekey.id,
                public_key=prekey.public_key,
            )
            for prekey in one_time_prekeys
        ]
    )


def _make_signed_prekey_payload(signed_prekey: SignedPreKey) -> SignedPreKeyPayload:
    return SignedPreKeyPayload(
        id=signed_prekey.prekey_id,
        public_key=signed_prekey.public_key,
        expires_at=canonicalize_utc_datetime(signed_prekey.expires_at),
    )


def register_prekey_bundle(
    user_id: str,
    username: str,
    session_id: str,
    req: PrekeyBundleRegistrationRequest,
) -> PrekeyBundleRegistrationResponse:
    now = _now_utc()
    _verify_bundle_signature(
        ik_pub_sig=req.identity_signing_key,
        username=username,
        ik_pub_dh=req.identity_dh_key,
        signed_prekey=req.signed_prekey,
        sig_b64=req.bundle_signature,
    )
    _require_future_signed_prekey(req.signed_prekey, now)

    with get_session() as session:
        user = session.query(User).filter_by(id=user_id).one()

        device = Device(
            user_id=user_id,
            ik_pub_sig=req.identity_signing_key,
            ik_pub_dh=req.identity_dh_key,
        )
        session.add(device)
        session.flush()

        user.active_device_id = device.id

        session.add(
            SignedPreKey(
                device_id=device.id,
                prekey_id=req.signed_prekey.id,
                public_key=req.signed_prekey.public_key,
                bundle_signature=req.bundle_signature,
                expires_at=req.signed_prekey.expires_at,
                is_current=True,
            )
        )
        _store_one_time_prekeys(session, device.id, req.one_time_prekeys)
        activate_device_session(session, session_id, user_id, device.id, now)

        return PrekeyBundleRegistrationResponse(device_id=device.id)


def replace_signed_prekey(
    user_id: str,
    device_id: str,
    username: str,
    req: SignedPreKeyReplacementRequest,
) -> None:
    now = _now_utc()
    cutoff = now - SIGNED_PREKEY_RETENTION
    _require_future_signed_prekey(req.signed_prekey, now)

    with get_session() as session:
        device = _require_active_device(session, user_id, device_id)
        _verify_bundle_signature(
            ik_pub_sig=device.ik_pub_sig,
            username=username,
            ik_pub_dh=device.ik_pub_dh,
            signed_prekey=req.signed_prekey,
            sig_b64=req.bundle_signature,
        )

        session.query(SignedPreKey).filter_by(device_id=device.id, is_current=True).update(
            {
                SignedPreKey.is_current: False,
                SignedPreKey.replaced_at: now,
            },
            synchronize_session=False,
        )
        session.add(
            SignedPreKey(
                device_id=device.id,
                prekey_id=req.signed_prekey.id,
                public_key=req.signed_prekey.public_key,
                bundle_signature=req.bundle_signature,
                expires_at=req.signed_prekey.expires_at,
                is_current=True,
            )
        )
        session.query(SignedPreKey).filter(
            SignedPreKey.device_id == device.id,
            SignedPreKey.is_current.is_(False),
            SignedPreKey.replaced_at.is_not(None),
            SignedPreKey.replaced_at < cutoff,
        ).delete(synchronize_session=False)


def upload_one_time_prekeys(
    user_id: str,
    device_id: str,
    req: OneTimePreKeyUploadRequest,
) -> OneTimePreKeyUploadResponse:
    with get_session() as session:
        device = _require_active_device(session, user_id, device_id)
        _store_one_time_prekeys(session, device.id, req.one_time_prekeys)
        return OneTimePreKeyUploadResponse(uploaded=len(req.one_time_prekeys))


def _claim_one_time_prekey(session, device_id: str):
    claim_stmt = (
        delete(OneTimePrekey)
        .where(
            OneTimePrekey.device_id == device_id,
            OneTimePrekey.prekey_id
            == (
                select(OneTimePrekey.prekey_id)
                .where(OneTimePrekey.device_id == device_id)
                .order_by(OneTimePrekey.created_at.asc(), OneTimePrekey.prekey_id.asc())
                .limit(1)
                .scalar_subquery()
            ),
        )
        .returning(OneTimePrekey.prekey_id, OneTimePrekey.public_key)
    )
    return session.execute(claim_stmt).one_or_none()


def claim_prekey_bundle(username: str) -> PrekeyBundleClaimResponse:
    canonical_username = username.lower()
    now = _now_utc()

    with get_session() as session:
        device = (
            session.query(Device)
            .join(User, Device.user_id == User.id)
            .filter(User.username == canonical_username, Device.id == User.active_device_id)
            .one_or_none()
        )
        if device is None:
            raise _prekey_bundle_not_found()

        signed_prekey = session.query(SignedPreKey).filter_by(
            device_id=device.id,
            is_current=True,
        ).one_or_none()
        if signed_prekey is None or canonicalize_utc_datetime(signed_prekey.expires_at) <= now:
            raise _prekey_bundle_not_found()

        claimed_one_time_prekey = _claim_one_time_prekey(session, device.id)
        one_time_prekey = None
        if claimed_one_time_prekey is not None:
            one_time_prekey = OneTimePreKeyPayload(
                id=claimed_one_time_prekey.prekey_id,
                public_key=claimed_one_time_prekey.public_key,
            )

        return PrekeyBundleClaimResponse(
            username=canonical_username,
            device_id=device.id,
            identity_signing_key=device.ik_pub_sig,
            identity_dh_key=device.ik_pub_dh,
            signed_prekey=_make_signed_prekey_payload(signed_prekey),
            bundle_signature=signed_prekey.bundle_signature,
            one_time_prekey=one_time_prekey,
        )
