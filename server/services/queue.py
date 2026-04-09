from datetime import datetime, timedelta, timezone
from enum import StrEnum

from config import cfg
from database import get_session
from models import QueuedPacket, User


class EnqueueResult(StrEnum):
    QUEUED = "queued"
    RECIPIENT_NOT_FOUND = "recipient_not_found"
    QUEUE_FULL = "queue_full"


def enqueue_packet(
    recipient: str,
    sender: str,
    payload: str,
    recipient_device_id: str | None = None,
) -> EnqueueResult:
    with get_session() as session:
        user = session.query(User).filter_by(username=recipient).one_or_none()
        if user is None:
            return EnqueueResult.RECIPIENT_NOT_FOUND
        count = session.query(QueuedPacket).filter_by(recipient=recipient).count()
        if count >= cfg.queue.max_per_recipient:
            return EnqueueResult.QUEUE_FULL
        session.add(QueuedPacket(
            recipient=recipient,
            sender=sender,
            payload=payload,
            recipient_device_id=recipient_device_id,
            expires_at=datetime.now(timezone.utc) + timedelta(seconds=cfg.queue.ttl_seconds),
        ))
        return EnqueueResult.QUEUED


def fetch_queued_packets(recipient: str) -> list[QueuedPacket]:
    with get_session() as session:
        now = datetime.now(timezone.utc)
        session.query(QueuedPacket).filter(
            QueuedPacket.recipient == recipient,
            QueuedPacket.expires_at <= now,
        ).delete(synchronize_session=False)
        packets = (
            session.query(QueuedPacket)
            .filter(QueuedPacket.recipient == recipient)
            .order_by(QueuedPacket.id)
            .all()
        )
        session.expunge_all()
        return packets


def delete_queued_packet(packet_id: int) -> None:
    with get_session() as session:
        session.query(QueuedPacket).filter_by(id=packet_id).delete(synchronize_session=False)


def purge_all_expired() -> int:
    with get_session() as session:
        count = session.query(QueuedPacket).filter(
            QueuedPacket.expires_at <= datetime.now(timezone.utc),
        ).delete(synchronize_session=False)
        return count
