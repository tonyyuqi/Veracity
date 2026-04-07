from __future__ import annotations

import json
from datetime import datetime

from sqlalchemy import func, or_

from crypto.secret_cipher import SecretCipher
from models.chat_message_status import ChatMessageStatus
from models.envelope import (
    ChatMessageEnvelope,
    DestructTimerUpdateEnvelope,
    EnvelopeType,
    MessageRejectedEnvelope,
    StorageRequiredEnvelope,
)
from models.message_destruct_timer_option import MessageDestructTimerOption
from storage.database_types import (
    ChatMessageEnvelopeRow,
    DatabaseBase,
    DestructTimerUpdateEnvelopeRow,
    MessageRejectedEnvelopeRow,
    StorageRequiredEnvelopeTimelineRow,
)
from storage.local_database import Database
from storage.secret_key_provider import KeyringKeyProvider


class EnvelopeStore:
    _PURPOSE = "local-envelope"

    def __init__(self, db: Database | None = None) -> None:
        self._db = db or Database()
        self._cipher = SecretCipher.for_purpose(self._PURPOSE, KeyringKeyProvider().get_root_key())
        self._db.create_tables(DatabaseBase)

    def save_envelope(self, logged_in_username: str, envelope: StorageRequiredEnvelope) -> None:
        owner_username = _normalize_non_empty(logged_in_username, "owner_username")
        with self._db.session() as session:
            if isinstance(envelope, ChatMessageEnvelope):
                chat_row = ChatMessageEnvelopeRow(
                    msg_id=envelope.msg_id,
                    ttl=envelope.ttl,
                    expire_at=envelope.expire_at,
                    status=envelope.status.value,
                    sealed_message_text=self._cipher.seal_text(
                        envelope.message_text,
                        context=self._field_context(
                            owner_username=owner_username,
                            envelope_type=EnvelopeType.CHAT_MESSAGE,
                            field_name="message_text",
                            sender=envelope.sender,
                            receiver=envelope.receiver,
                            sent_at=envelope.sent_at,
                            msg_id=envelope.msg_id,
                        ),
                    ),
                )
                session.add(chat_row)
                session.flush()
                session.add(StorageRequiredEnvelopeTimelineRow(
                    owner_username=owner_username,
                    envelope_type=EnvelopeType.CHAT_MESSAGE.value,
                    sender=envelope.sender,
                    receiver=envelope.receiver,
                    sent_at=envelope.sent_at,
                    envelope_payload_id=chat_row.id,
                ))
            elif isinstance(envelope, DestructTimerUpdateEnvelope):
                update_row = DestructTimerUpdateEnvelopeRow(
                    sealed_new_timer=self._cipher.seal_text(
                        json.dumps(envelope.new_timer.ttl_seconds),
                        context=self._field_context(
                            owner_username=owner_username,
                            envelope_type=EnvelopeType.DESTRUCT_TIMER_UPDATE,
                            field_name="new_timer",
                            sender=envelope.sender,
                            receiver=envelope.receiver,
                            sent_at=envelope.sent_at,
                        ),
                    ),
                )
                session.add(update_row)
                session.flush()
                session.add(StorageRequiredEnvelopeTimelineRow(
                    owner_username=owner_username,
                    envelope_type=EnvelopeType.DESTRUCT_TIMER_UPDATE.value,
                    sender=envelope.sender,
                    receiver=envelope.receiver,
                    sent_at=envelope.sent_at,
                    envelope_payload_id=update_row.id,
                ))
            elif isinstance(envelope, MessageRejectedEnvelope):
                rejected_row = MessageRejectedEnvelopeRow(
                    sealed_rejected_msg_id=self._cipher.seal_text(
                        envelope.rejected_msg_id,
                        context=self._field_context(
                            owner_username=owner_username,
                            envelope_type=EnvelopeType.MESSAGE_REJECTED,
                            field_name="rejected_msg_id",
                            sender=envelope.sender,
                            receiver=envelope.receiver,
                            sent_at=envelope.sent_at,
                        ),
                    ),
                )
                session.add(rejected_row)
                session.flush()
                session.add(StorageRequiredEnvelopeTimelineRow(
                    owner_username=owner_username,
                    envelope_type=EnvelopeType.MESSAGE_REJECTED.value,
                    sender=envelope.sender,
                    receiver=envelope.receiver,
                    sent_at=envelope.sent_at,
                    envelope_payload_id=rejected_row.id,
                ))
            else:
                raise TypeError("envelope should be a StorageRequiredEnvelope instance.")

    def all_envelopes(self, logged_in_username: str) -> list[StorageRequiredEnvelope]:
        owner_username = _normalize_non_empty(logged_in_username, "owner_username")
        with self._db.session() as session:
            chat_message_rows = (
                session.query(StorageRequiredEnvelopeTimelineRow, ChatMessageEnvelopeRow)
                .join(
                    ChatMessageEnvelopeRow,
                    ChatMessageEnvelopeRow.id == StorageRequiredEnvelopeTimelineRow.envelope_payload_id,
                )
                .filter(
                    StorageRequiredEnvelopeTimelineRow.owner_username == owner_username,
                    StorageRequiredEnvelopeTimelineRow.envelope_type == EnvelopeType.CHAT_MESSAGE.value,
                )
                .all()
            )
            destruct_timer_update_rows = (
                session.query(StorageRequiredEnvelopeTimelineRow, DestructTimerUpdateEnvelopeRow)
                .join(
                    DestructTimerUpdateEnvelopeRow,
                    DestructTimerUpdateEnvelopeRow.id == StorageRequiredEnvelopeTimelineRow.envelope_payload_id,
                )
                .filter(
                    StorageRequiredEnvelopeTimelineRow.owner_username == owner_username,
                    StorageRequiredEnvelopeTimelineRow.envelope_type == EnvelopeType.DESTRUCT_TIMER_UPDATE.value,
                )
                .all()
            )
            message_rejected_rows = (
                session.query(StorageRequiredEnvelopeTimelineRow, MessageRejectedEnvelopeRow)
                .join(
                    MessageRejectedEnvelopeRow,
                    MessageRejectedEnvelopeRow.id == StorageRequiredEnvelopeTimelineRow.envelope_payload_id,
                )
                .filter(
                    StorageRequiredEnvelopeTimelineRow.owner_username == owner_username,
                    StorageRequiredEnvelopeTimelineRow.envelope_type == EnvelopeType.MESSAGE_REJECTED.value,
                )
                .all()
            )

        timeline_items: list[tuple[int, StorageRequiredEnvelope]] = []
        for timeline_row, chat_message_row in chat_message_rows:
            timeline_items.append((
                timeline_row.id,
                ChatMessageEnvelope(
                    sender=timeline_row.sender,
                    receiver=timeline_row.receiver,
                    msg_id=chat_message_row.msg_id,
                    sent_at=timeline_row.sent_at,
                    message_text=self._cipher.open_text(
                        chat_message_row.sealed_message_text,
                        context=self._field_context(
                            owner_username=owner_username,
                            envelope_type=EnvelopeType.CHAT_MESSAGE,
                            field_name="message_text",
                            sender=timeline_row.sender,
                            receiver=timeline_row.receiver,
                            sent_at=timeline_row.sent_at,
                            msg_id=chat_message_row.msg_id,
                        ),
                    ),
                    ttl=chat_message_row.ttl,
                    expire_at=chat_message_row.expire_at,
                    status=ChatMessageStatus(chat_message_row.status),
                ),
            ))
        for timeline_row, destruct_timer_update_row in destruct_timer_update_rows:
            timeline_items.append((
                timeline_row.id,
                DestructTimerUpdateEnvelope(
                    sender=timeline_row.sender,
                    receiver=timeline_row.receiver,
                    new_timer=MessageDestructTimerOption(
                        json.loads(
                            self._cipher.open_text(
                                destruct_timer_update_row.sealed_new_timer,
                                context=self._field_context(
                                    owner_username=owner_username,
                                    envelope_type=EnvelopeType.DESTRUCT_TIMER_UPDATE,
                                    field_name="new_timer",
                                    sender=timeline_row.sender,
                                    receiver=timeline_row.receiver,
                                    sent_at=timeline_row.sent_at,
                                ),
                            )
                        )
                    ),
                    sent_at=timeline_row.sent_at,
                ),
            ))
        for timeline_row, message_rejected_row in message_rejected_rows:
            timeline_items.append((
                timeline_row.id,
                MessageRejectedEnvelope(
                    sender=timeline_row.sender,
                    receiver=timeline_row.receiver,
                    sent_at=timeline_row.sent_at,
                    rejected_msg_id=self._cipher.open_text(
                        message_rejected_row.sealed_rejected_msg_id,
                        context=self._field_context(
                            owner_username=owner_username,
                            envelope_type=EnvelopeType.MESSAGE_REJECTED,
                            field_name="rejected_msg_id",
                            sender=timeline_row.sender,
                            receiver=timeline_row.receiver,
                            sent_at=timeline_row.sent_at,
                        ),
                    ),
                ),
            ))

        timeline_items.sort(key=lambda item: (item[1].sent_at, item[0]))
        return [item[1] for item in timeline_items]

    def get_latest_destruct_timer_option(
        self,
        logged_in_username: str,
        contact_username: str,
    ) -> MessageDestructTimerOption:
        owner_username = _normalize_non_empty(logged_in_username, "owner_username")
        normalized_contact_username = _normalize_non_empty(contact_username, "contact_username")
        with self._db.session() as session:
            latest_row = (
                session.query(StorageRequiredEnvelopeTimelineRow, DestructTimerUpdateEnvelopeRow)
                .join(
                    DestructTimerUpdateEnvelopeRow,
                    DestructTimerUpdateEnvelopeRow.id == StorageRequiredEnvelopeTimelineRow.envelope_payload_id,
                )
                .filter(
                    StorageRequiredEnvelopeTimelineRow.owner_username == owner_username,
                    StorageRequiredEnvelopeTimelineRow.envelope_type == EnvelopeType.DESTRUCT_TIMER_UPDATE.value,
                    or_(
                        (
                            (StorageRequiredEnvelopeTimelineRow.sender == owner_username)
                            & (StorageRequiredEnvelopeTimelineRow.receiver == normalized_contact_username)
                        ),
                        (
                            (StorageRequiredEnvelopeTimelineRow.sender == normalized_contact_username)
                            & (StorageRequiredEnvelopeTimelineRow.receiver == owner_username)
                        ),
                    ),
                )
                .order_by(
                    StorageRequiredEnvelopeTimelineRow.sent_at.desc(),
                    StorageRequiredEnvelopeTimelineRow.id.desc(),
                )
                .first()
            )
        if latest_row is None:
            return MessageDestructTimerOption.OFF
        timeline_row, update_row = latest_row
        ttl_seconds = json.loads(
            self._cipher.open_text(
                update_row.sealed_new_timer,
                context=self._field_context(
                    owner_username=owner_username,
                    envelope_type=EnvelopeType.DESTRUCT_TIMER_UPDATE,
                    field_name="new_timer",
                    sender=timeline_row.sender,
                    receiver=timeline_row.receiver,
                    sent_at=timeline_row.sent_at,
                ),
            )
        )
        return MessageDestructTimerOption(ttl_seconds)

    def get_contacts_unread_counts(self, logged_in_username: str, contact_usernames: list[str]) -> dict[str, int]:
        owner_username = _normalize_non_empty(logged_in_username, "owner_username")
        normalized_contact_usernames = [
            username.strip()
            for username in contact_usernames
            if username and username.strip()
        ]
        if not normalized_contact_usernames:
            return {}

        with self._db.session() as session:
            rows = (
                session.query(
                    StorageRequiredEnvelopeTimelineRow.sender,
                    func.count(ChatMessageEnvelopeRow.id),
                )
                .join(
                    ChatMessageEnvelopeRow,
                    ChatMessageEnvelopeRow.id == StorageRequiredEnvelopeTimelineRow.envelope_payload_id,
                )
                .filter(
                    StorageRequiredEnvelopeTimelineRow.owner_username == owner_username,
                    StorageRequiredEnvelopeTimelineRow.envelope_type == EnvelopeType.CHAT_MESSAGE.value,
                    StorageRequiredEnvelopeTimelineRow.sender.in_(normalized_contact_usernames),
                    StorageRequiredEnvelopeTimelineRow.sender != owner_username,
                    StorageRequiredEnvelopeTimelineRow.receiver == owner_username,
                    ChatMessageEnvelopeRow.status != ChatMessageStatus.READ.value,
                )
                .group_by(StorageRequiredEnvelopeTimelineRow.sender)
                .all()
            )

        unread_counts = {username: 0 for username in normalized_contact_usernames}
        for sender_username, unread_count in rows:
            unread_counts[str(sender_username)] = int(unread_count)
        return unread_counts

    def get_next_chat_message_expire_at(
        self,
        logged_in_username: str,
        contact_username: str | None = None,
    ) -> datetime | None:
        owner_username = _normalize_non_empty(logged_in_username, "owner_username")
        normalized_contact_username = _normalize_optional(contact_username)
        with self._db.session() as session:
            query = (
                session.query(ChatMessageEnvelopeRow.expire_at)
                .join(
                    StorageRequiredEnvelopeTimelineRow,
                    StorageRequiredEnvelopeTimelineRow.envelope_payload_id == ChatMessageEnvelopeRow.id,
                )
                .filter(
                    StorageRequiredEnvelopeTimelineRow.owner_username == owner_username,
                    StorageRequiredEnvelopeTimelineRow.envelope_type == EnvelopeType.CHAT_MESSAGE.value,
                    ChatMessageEnvelopeRow.expire_at.is_not(None),
                )
            )
            if normalized_contact_username is not None:
                query = query.filter(
                    or_(
                        (
                            (StorageRequiredEnvelopeTimelineRow.sender == owner_username)
                            & (StorageRequiredEnvelopeTimelineRow.receiver == normalized_contact_username)
                        ),
                        (
                            (StorageRequiredEnvelopeTimelineRow.sender == normalized_contact_username)
                            & (StorageRequiredEnvelopeTimelineRow.receiver == owner_username)
                        ),
                    ),
                )
            next_expire_at = query.order_by(ChatMessageEnvelopeRow.expire_at.asc()).first()
        if next_expire_at is None:
            return None
        return next_expire_at[0]

    def delete_expired_chat_messages(
        self,
        logged_in_username: str,
        now: datetime,
        contact_username: str | None = None,
    ) -> set[str]:
        owner_username = _normalize_non_empty(logged_in_username, "owner_username")
        normalized_contact_username = _normalize_optional(contact_username)
        with self._db.session() as session:
            query = (
                session.query(StorageRequiredEnvelopeTimelineRow, ChatMessageEnvelopeRow)
                .join(
                    ChatMessageEnvelopeRow,
                    ChatMessageEnvelopeRow.id == StorageRequiredEnvelopeTimelineRow.envelope_payload_id,
                )
                .filter(
                    StorageRequiredEnvelopeTimelineRow.owner_username == owner_username,
                    StorageRequiredEnvelopeTimelineRow.envelope_type == EnvelopeType.CHAT_MESSAGE.value,
                    ChatMessageEnvelopeRow.expire_at.is_not(None),
                    ChatMessageEnvelopeRow.expire_at <= now,
                )
            )
            if normalized_contact_username is not None:
                query = query.filter(
                    or_(
                        (
                            (StorageRequiredEnvelopeTimelineRow.sender == owner_username)
                            & (StorageRequiredEnvelopeTimelineRow.receiver == normalized_contact_username)
                        ),
                        (
                            (StorageRequiredEnvelopeTimelineRow.sender == normalized_contact_username)
                            & (StorageRequiredEnvelopeTimelineRow.receiver == owner_username)
                        ),
                    ),
                )

            expired_rows = query.all()
            affected_contacts: set[str] = set()
            for timeline_row, chat_row in expired_rows:
                affected_contacts.add(_conversation_peer_username(owner_username, timeline_row.sender, timeline_row.receiver))
                session.delete(timeline_row)
                session.delete(chat_row)
        return affected_contacts

    def update_chat_message_status(
        self,
        logged_in_username: str,
        msg_id: str,
        status: ChatMessageStatus,
    ) -> bool:
        owner_username = _normalize_non_empty(logged_in_username, "owner_username")
        normalized_msg_id = _normalize_non_empty(msg_id, "msg_id")
        with self._db.session() as session:
            chat_row = (
                session.query(ChatMessageEnvelopeRow)
                .join(
                    StorageRequiredEnvelopeTimelineRow,
                    StorageRequiredEnvelopeTimelineRow.envelope_payload_id == ChatMessageEnvelopeRow.id,
                )
                .filter(
                    StorageRequiredEnvelopeTimelineRow.owner_username == owner_username,
                    StorageRequiredEnvelopeTimelineRow.envelope_type == EnvelopeType.CHAT_MESSAGE.value,
                    ChatMessageEnvelopeRow.msg_id == normalized_msg_id,
                )
                .one_or_none()
            )
            if chat_row is None or chat_row.status == status.value:
                return False
            chat_row.status = status.value
        return True

    def mark_incoming_messages_as_read(
        self,
        logged_in_username: str,
        contact_username: str,
        visible_message_ids: list[str],
    ) -> list[str]:
        owner_username = _normalize_non_empty(logged_in_username, "owner_username")
        normalized_contact_username = _normalize_non_empty(contact_username, "contact_username")
        normalized_message_ids = [message_id.strip() for message_id in visible_message_ids if message_id and message_id.strip()]
        if not normalized_message_ids:
            return []

        with self._db.session() as session:
            rows = (
                session.query(ChatMessageEnvelopeRow)
                .join(
                    StorageRequiredEnvelopeTimelineRow,
                    StorageRequiredEnvelopeTimelineRow.envelope_payload_id == ChatMessageEnvelopeRow.id,
                )
                .filter(
                    StorageRequiredEnvelopeTimelineRow.owner_username == owner_username,
                    StorageRequiredEnvelopeTimelineRow.envelope_type == EnvelopeType.CHAT_MESSAGE.value,
                    StorageRequiredEnvelopeTimelineRow.sender == normalized_contact_username,
                    StorageRequiredEnvelopeTimelineRow.receiver == owner_username,
                    ChatMessageEnvelopeRow.msg_id.in_(normalized_message_ids),
                    ChatMessageEnvelopeRow.status != ChatMessageStatus.READ.value,
                )
                .all()
            )
            updated_message_ids: list[str] = []
            for row in rows:
                row.status = ChatMessageStatus.READ.value
                updated_message_ids.append(row.msg_id)
        return updated_message_ids

    @staticmethod
    def _field_context(
        *,
        owner_username: str,
        envelope_type: EnvelopeType,
        field_name: str,
        sender: str,
        receiver: str,
        sent_at: datetime,
        msg_id: str = "",
    ) -> bytes:
        return (
            f"{owner_username}:{envelope_type.value}:{field_name}:{sender}:{receiver}:{sent_at.isoformat()}:{msg_id}"
        ).encode("utf-8")

def _normalize_non_empty(value: str, field_name: str) -> str:
    normalized = value.strip()
    if not normalized:
        raise ValueError(f"{field_name} cannot be empty")
    return normalized


def _normalize_optional(value: str | None) -> str | None:
    if value is None:
        return None
    normalized = value.strip()
    return normalized or None


def _conversation_peer_username(owner_username: str, sender: str, receiver: str) -> str:
    if sender == owner_username and receiver == owner_username:
        return owner_username
    if sender == owner_username:
        return receiver
    return sender
