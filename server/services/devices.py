from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy import delete, select

from database import get_session
from models import Device, OneTimePrekey, SignedPreKey, User
from schemas.devices import (
    DeviceRegistrationRequest,
    DeviceRegistrationResponse,
    KeyBundleResponse,
    OneTimePrekeyUploadRequest,
    OneTimePrekeyUploadResponse,
    SignedPreKeyRotationRequest,
)

SIGNED_PREKEY_RETENTION = timedelta(days=7)


def _active_device_required() -> HTTPException:
    return HTTPException(status_code=409, detail="Active device required")


def _key_bundle_not_found() -> HTTPException:
    return HTTPException(status_code=404, detail="Key bundle not found")


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _require_active_device(session, user_id: str) -> Device:
    device = session.query(Device).filter_by(user_id=user_id, is_active=True).one_or_none()
    if device is None:
        raise _active_device_required()
    return device


def _store_onetime_prekeys(session, device_id: str, opk_pubs: list[str]) -> None:
    session.add_all([
        OneTimePrekey(device_id=device_id, public_key=opk_pub)
        for opk_pub in opk_pubs
    ])


def register_device(user_id: str, req: DeviceRegistrationRequest) -> DeviceRegistrationResponse:
    with get_session() as session:
        session.query(Device).filter_by(user_id=user_id, is_active=True).update(
            {Device.is_active: False},
            synchronize_session=False,
        )

        device = Device(user_id=user_id, is_active=True, ik_pub=req.ik_pub)
        session.add(device)
        session.flush()

        session.add(
            SignedPreKey(
                device_id=device.id,
                public_key=req.spk_pub,
                signature=req.spk_sig,
                is_current=True,
            )
        )
        _store_onetime_prekeys(session, device.id, req.opk_pubs)

        return DeviceRegistrationResponse(device_id=device.id)


def rotate_signed_prekey(user_id: str, req: SignedPreKeyRotationRequest) -> None:
    now = _now_utc()
    cutoff = now - SIGNED_PREKEY_RETENTION

    with get_session() as session:
        device = _require_active_device(session, user_id)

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
                public_key=req.spk_pub,
                signature=req.spk_sig,
                is_current=True,
            )
        )
        session.query(SignedPreKey).filter(
            SignedPreKey.device_id == device.id,
            SignedPreKey.is_current.is_(False),
            SignedPreKey.replaced_at.is_not(None),
            SignedPreKey.replaced_at < cutoff,
        ).delete(synchronize_session=False)


def upload_onetime_prekeys(
    user_id: str,
    req: OneTimePrekeyUploadRequest,
) -> OneTimePrekeyUploadResponse:
    with get_session() as session:
        device = _require_active_device(session, user_id)
        _store_onetime_prekeys(session, device.id, req.opk_pubs)
        return OneTimePrekeyUploadResponse(uploaded=len(req.opk_pubs))


def _claim_onetime_prekey(session, device_id: str):
    claim_stmt = (
        delete(OneTimePrekey)
        .where(
            OneTimePrekey.id
            == (
                select(OneTimePrekey.id)
                .where(OneTimePrekey.device_id == device_id)
                .order_by(OneTimePrekey.created_at.asc(), OneTimePrekey.id.asc())
                .limit(1)
                .scalar_subquery()
            )
        )
        .returning(OneTimePrekey.id, OneTimePrekey.public_key)
    )
    return session.execute(claim_stmt).one_or_none()


def claim_key_bundle(username: str) -> KeyBundleResponse:
    canonical_username = username.lower()

    with get_session() as session:
        device = (
            session.query(Device)
            .join(User, Device.user_id == User.id)
            .filter(User.username == canonical_username, Device.is_active.is_(True))
            .one_or_none()
        )
        if device is None:
            raise _key_bundle_not_found()

        signed_prekey = session.query(SignedPreKey).filter_by(
            device_id=device.id,
            is_current=True,
        ).one_or_none()
        if signed_prekey is None:
            raise _key_bundle_not_found()

        claimed_onetime_prekey = _claim_onetime_prekey(session, device.id)

        opk_id = None
        opk_pub = None
        if claimed_onetime_prekey is not None:
            opk_id = claimed_onetime_prekey.id
            opk_pub = claimed_onetime_prekey.public_key

        return KeyBundleResponse(
            device_id=device.id,
            ik_pub=device.ik_pub,
            spk_id=signed_prekey.id,
            spk_pub=signed_prekey.public_key,
            spk_sig=signed_prekey.signature,
            opk_id=opk_id,
            opk_pub=opk_pub,
        )
