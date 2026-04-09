from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum

from database import get_session
from models import Device, RecipientDeviceTrust, User


@dataclass(frozen=True, slots=True)
class RecipientDeviceCheck:
    recipient_exists: bool
    active_device_id: str | None = None
    identity_signing_key: str | None = None
    identity_dh_key: str | None = None
    device_changed: bool = False


class TrustRecipientDeviceResult(str, Enum):
    UPDATED = "updated"
    RECIPIENT_NOT_FOUND = "recipient_not_found"
    NO_ACTIVE_DEVICE = "no_active_device"
    ACTIVE_DEVICE_MISMATCH = "active_device_mismatch"


def verify_recipient_device(sender: str, recipient: str) -> RecipientDeviceCheck:
    with get_session() as session:
        user = session.query(User).filter_by(username=recipient).one_or_none()
        if user is None:
            return RecipientDeviceCheck(recipient_exists=False)

        device = _load_active_device(session, user)
        if device is None:
            return RecipientDeviceCheck(recipient_exists=True)

        trust = session.get(RecipientDeviceTrust, (sender, recipient))
        if trust is None:
            session.add(
                RecipientDeviceTrust(
                    sender_username=sender,
                    recipient_username=recipient,
                    trusted_device_id=device.id,
                )
            )
            return RecipientDeviceCheck(
                recipient_exists=True,
                active_device_id=device.id,
                identity_signing_key=device.ik_pub_sig,
                identity_dh_key=device.ik_pub_dh,
            )

        if trust.trusted_device_id != device.id:
            return RecipientDeviceCheck(
                recipient_exists=True,
                active_device_id=device.id,
                identity_signing_key=device.ik_pub_sig,
                identity_dh_key=device.ik_pub_dh,
                device_changed=True,
            )

        trust.updated_at = _now_utc()
        return RecipientDeviceCheck(
            recipient_exists=True,
            active_device_id=device.id,
            identity_signing_key=device.ik_pub_sig,
            identity_dh_key=device.ik_pub_dh,
        )


def queued_packet_matches_active_device(recipient: str, expected_device_id: str | None) -> bool:
    if not expected_device_id:
        return True
    return resolve_active_recipient_device_id(recipient) == expected_device_id


def trust_recipient_device(sender: str, recipient: str, trusted_device_id: str) -> TrustRecipientDeviceResult:
    with get_session() as session:
        user = session.query(User).filter_by(username=recipient).one_or_none()
        if user is None:
            return TrustRecipientDeviceResult.RECIPIENT_NOT_FOUND

        device = _load_active_device(session, user)
        if device is None:
            return TrustRecipientDeviceResult.NO_ACTIVE_DEVICE
        if device.id != trusted_device_id:
            return TrustRecipientDeviceResult.ACTIVE_DEVICE_MISMATCH

        trust = session.get(RecipientDeviceTrust, (sender, recipient))
        if trust is None:
            session.add(
                RecipientDeviceTrust(
                    sender_username=sender,
                    recipient_username=recipient,
                    trusted_device_id=device.id,
                )
            )
            return TrustRecipientDeviceResult.UPDATED

        trust.trusted_device_id = device.id
        trust.updated_at = _now_utc()
        return TrustRecipientDeviceResult.UPDATED


def resolve_active_recipient_device_id(recipient: str) -> str | None:
    with get_session() as session:
        user = session.query(User).filter_by(username=recipient).one_or_none()
        if user is None:
            return None
        device = _load_active_device(session, user)
        if device is None:
            return None
        return device.id


def _load_active_device(session, user: User) -> Device | None:
    if user.active_device_id is None:
        return None
    return session.query(Device).filter_by(id=user.active_device_id, user_id=user.id).one_or_none()


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)
