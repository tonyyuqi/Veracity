from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import func
from typing_extensions import deprecated

from crypto.secret_cipher import SecretCipher
from models.envelope import (
    EnvelopeType,
    StorageRequiredEnvelope,
)
from storage.database_types import DatabaseBase, StorageRequiredEnvelopeTimelineRow
from storage.envelope_codecs import build_default_envelope_codec_registry
from storage.local_database import Database
from storage.secret_key_provider import KeyringKeyProvider
from models.chat_message_status import ChatMessageStatus
from models.message_destruct_timer_option import MessageDestructTimerOption


@dataclass(frozen=True, slots=True)
class StorageRequiredEnvelopeEntry:
    timeline_id: int
    envelope: StorageRequiredEnvelope


@dataclass(frozen=True, slots=True)
class StorageRequiredEnvelopeEntryPage:
    entries: list[StorageRequiredEnvelopeEntry]
    has_more: bool
    next_before_timeline_id: int | None


@dataclass(frozen=True, slots=True)
class ExpiredChatMessageEntry:
    peer_username: str
    msg_id: str


class EnvelopeStore:
    _PURPOSE = "local-envelope"

    def __init__(
        self,
        db: Database | None = None,
        cipher: SecretCipher | None = None,
    ) -> None:
        self._db = db or Database()
        self._cipher = cipher or SecretCipher.for_purpose(self._PURPOSE, KeyringKeyProvider().get_root_key())
        self._codec_registry = build_default_envelope_codec_registry()
        self._db.create_tables(DatabaseBase)

    def save_envelope(self, logged_in_username: str, envelope: StorageRequiredEnvelope) -> None:
        owner_username = _normalize_non_empty(logged_in_username, "owner_username")
        timeline_row = self._build_row_from_envelope(owner_username, envelope)
        with self._db.session() as session:
            session.add(timeline_row)

    @deprecated("Use `get_chat_page()` instead so callers can paginate one chat at a time.")
    def all_envelopes(self, logged_in_username: str) -> list[StorageRequiredEnvelope]:
        owner_username = _normalize_non_empty(logged_in_username, "owner_username")
        with self._db.session() as session:
            timeline_rows = (
                session.query(StorageRequiredEnvelopeTimelineRow)
                .filter(StorageRequiredEnvelopeTimelineRow.owner_username == owner_username)
                .order_by(
                    StorageRequiredEnvelopeTimelineRow.sent_at.asc(),
                    StorageRequiredEnvelopeTimelineRow.id.asc(),
                )
                .all()
            )
        return [
            self._build_envelope_from_timeline_row(owner_username, timeline_row)
            for timeline_row in timeline_rows
        ]

    def get_chat_page(
        self,
        logged_in_username: str,
        contact_username: str,
        *,
        limit: int = 50,
        before_timeline_id: int | None = None,
    ) -> StorageRequiredEnvelopeEntryPage:
        owner_username = _normalize_non_empty(logged_in_username, "owner_username")
        normalized_contact_username = _normalize_non_empty(contact_username, "contact_username")
        if limit <= 0:
            raise ValueError("`limit` must be positive")
        if before_timeline_id is not None and before_timeline_id <= 0:
            raise ValueError("`before_timeline_id` must be positive")

        with self._db.session() as session:
            query = (
                session.query(StorageRequiredEnvelopeTimelineRow)
                .filter(
                    StorageRequiredEnvelopeTimelineRow.owner_username == owner_username,
                    StorageRequiredEnvelopeTimelineRow.peer_username == normalized_contact_username,
                )
            )
            if before_timeline_id is not None:
                query = query.filter(StorageRequiredEnvelopeTimelineRow.id < before_timeline_id)
            timeline_rows = (
                query.order_by(StorageRequiredEnvelopeTimelineRow.id.desc())
                .limit(limit + 1)
                .all()
            )

        has_more = len(timeline_rows) > limit
        page_rows = timeline_rows[:limit]
        entries = [
            StorageRequiredEnvelopeEntry(
                timeline_id=timeline_row.id,
                envelope=self._build_envelope_from_timeline_row(owner_username, timeline_row),
            )
            for timeline_row in reversed(page_rows)
        ]
        next_before_timeline_id = min((entry.timeline_id for entry in entries), default=None) if has_more else None
        return StorageRequiredEnvelopeEntryPage(
            entries=entries,
            has_more=has_more,
            next_before_timeline_id=next_before_timeline_id,
        )

    def get_latest_destruct_timer_option(
        self,
        logged_in_username: str,
        contact_username: str,
    ) -> MessageDestructTimerOption:
        owner_username = _normalize_non_empty(logged_in_username, "owner_username")
        normalized_contact_username = _normalize_non_empty(contact_username, "contact_username")
        with self._db.session() as session:
            timeline_row = (
                session.query(StorageRequiredEnvelopeTimelineRow)
                .filter(
                    StorageRequiredEnvelopeTimelineRow.owner_username == owner_username,
                    StorageRequiredEnvelopeTimelineRow.peer_username == normalized_contact_username,
                    StorageRequiredEnvelopeTimelineRow.envelope_type == EnvelopeType.DESTRUCT_TIMER_UPDATE.value,
                )
                .order_by(
                    StorageRequiredEnvelopeTimelineRow.sent_at.desc(),
                    StorageRequiredEnvelopeTimelineRow.id.desc(),
                )
                .first()
            )
        if timeline_row is None:
            return MessageDestructTimerOption.OFF

        payload = self._open_payload(owner_username, timeline_row, EnvelopeType.DESTRUCT_TIMER_UPDATE)
        return MessageDestructTimerOption(payload.get("new_timer"))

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
                    StorageRequiredEnvelopeTimelineRow.peer_username,
                    func.count(StorageRequiredEnvelopeTimelineRow.id),
                )
                .filter(
                    StorageRequiredEnvelopeTimelineRow.owner_username == owner_username,
                    StorageRequiredEnvelopeTimelineRow.envelope_type == EnvelopeType.CHAT_MESSAGE.value,
                    StorageRequiredEnvelopeTimelineRow.peer_username.in_(normalized_contact_usernames),
                    StorageRequiredEnvelopeTimelineRow.sender != owner_username,
                    StorageRequiredEnvelopeTimelineRow.receiver == owner_username,
                    StorageRequiredEnvelopeTimelineRow.status != ChatMessageStatus.READ.value,
                )
                .group_by(StorageRequiredEnvelopeTimelineRow.peer_username)
                .all()
            )

        unread_counts = {username: 0 for username in normalized_contact_usernames}
        for peer_username, unread_count in rows:
            unread_counts[str(peer_username)] = int(unread_count)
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
                session.query(StorageRequiredEnvelopeTimelineRow.expire_at)
                .filter(
                    StorageRequiredEnvelopeTimelineRow.owner_username == owner_username,
                    StorageRequiredEnvelopeTimelineRow.envelope_type == EnvelopeType.CHAT_MESSAGE.value,
                    StorageRequiredEnvelopeTimelineRow.expire_at.is_not(None),
                )
            )
            if normalized_contact_username is not None:
                query = query.filter(StorageRequiredEnvelopeTimelineRow.peer_username == normalized_contact_username)
            next_expire_at = (
                query.order_by(
                    StorageRequiredEnvelopeTimelineRow.expire_at.asc(),
                    StorageRequiredEnvelopeTimelineRow.id.asc(),
                )
                .first()
            )
        if next_expire_at is None:
            return None
        return next_expire_at[0]

    def delete_expired_chat_messages(
        self,
        logged_in_username: str,
        now: datetime,
        contact_username: str | None = None,
    ) -> list[ExpiredChatMessageEntry]:
        owner_username = _normalize_non_empty(logged_in_username, "owner_username")
        normalized_contact_username = _normalize_optional(contact_username)
        with self._db.session() as session:
            query = (
                session.query(StorageRequiredEnvelopeTimelineRow)
                .filter(
                    StorageRequiredEnvelopeTimelineRow.owner_username == owner_username,
                    StorageRequiredEnvelopeTimelineRow.envelope_type == EnvelopeType.CHAT_MESSAGE.value,
                    StorageRequiredEnvelopeTimelineRow.expire_at.is_not(None),
                    StorageRequiredEnvelopeTimelineRow.expire_at <= now,
                )
            )
            if normalized_contact_username is not None:
                query = query.filter(StorageRequiredEnvelopeTimelineRow.peer_username == normalized_contact_username)

            expired_rows = query.all()
            expired_entries = [
                ExpiredChatMessageEntry(peer_username=row.peer_username, msg_id=row.msg_id or "")
                for row in expired_rows
                if row.msg_id
            ]
            for row in expired_rows:
                session.delete(row)
        return expired_entries

    def update_chat_message_status(
        self,
        logged_in_username: str,
        msg_id: str,
        status: ChatMessageStatus,
    ) -> bool:
        owner_username = _normalize_non_empty(logged_in_username, "owner_username")
        normalized_msg_id = _normalize_non_empty(msg_id, "msg_id")
        with self._db.session() as session:
            timeline_row = (
                session.query(StorageRequiredEnvelopeTimelineRow)
                .filter(
                    StorageRequiredEnvelopeTimelineRow.owner_username == owner_username,
                    StorageRequiredEnvelopeTimelineRow.envelope_type == EnvelopeType.CHAT_MESSAGE.value,
                    StorageRequiredEnvelopeTimelineRow.msg_id == normalized_msg_id,
                )
                .one_or_none()
            )
            if timeline_row is None:
                return False
            current_status = ChatMessageStatus(timeline_row.status or ChatMessageStatus.SENT.value)
            if not current_status.can_advance_to(status):
                return False
            timeline_row.status = status.value
        return True


    def mark_incoming_messages_as_read(
        self,
        logged_in_username: str,
        contact_username: str,
        visible_message_ids: list[str],
    ) -> list[str]:
        owner_username = _normalize_non_empty(logged_in_username, "owner_username")
        normalized_contact_username = _normalize_non_empty(contact_username, "contact_username")
        normalized_message_ids = [
            message_id.strip()
            for message_id in visible_message_ids
            if message_id and message_id.strip()
        ]
        if not normalized_message_ids:
            return []

        with self._db.session() as session:
            rows = (
                session.query(StorageRequiredEnvelopeTimelineRow)
                .filter(
                    StorageRequiredEnvelopeTimelineRow.owner_username == owner_username,
                    StorageRequiredEnvelopeTimelineRow.peer_username == normalized_contact_username,
                    StorageRequiredEnvelopeTimelineRow.envelope_type == EnvelopeType.CHAT_MESSAGE.value,
                    StorageRequiredEnvelopeTimelineRow.sender == normalized_contact_username,
                    StorageRequiredEnvelopeTimelineRow.receiver == owner_username,
                    StorageRequiredEnvelopeTimelineRow.msg_id.in_(normalized_message_ids),
                    StorageRequiredEnvelopeTimelineRow.status != ChatMessageStatus.READ.value,
                )
                .all()
            )
            updated_message_ids: list[str] = []
            for row in rows:
                row.status = ChatMessageStatus.READ.value
                if row.msg_id is not None:
                    updated_message_ids.append(row.msg_id)
        return updated_message_ids

    @staticmethod
    def _field_context(
        *,
        owner_username: str,
        envelope_type: EnvelopeType,
        sender: str,
        receiver: str,
        sent_at: datetime,
        msg_id: str = "",
        request_id: str = "",
    ) -> bytes:
        return (
            f"{owner_username}:{envelope_type.value}:payload:{sender}:{receiver}:{sent_at.isoformat()}:{msg_id}:{request_id}"
        ).encode("utf-8")

    def _build_row_from_envelope(
        self,
        owner_username: str,
        envelope: StorageRequiredEnvelope,
    ) -> StorageRequiredEnvelopeTimelineRow:
        codec = self._codec_registry.codec_for_envelope(envelope)
        payload = codec.to_payload(envelope)
        metadata = codec.to_metadata(envelope)

        return StorageRequiredEnvelopeTimelineRow(
            owner_username=owner_username,
            peer_username=_chat_peer_username(owner_username, envelope.sender, envelope.receiver),
            envelope_type=codec.envelope_type.value,
            sender=envelope.sender,
            receiver=envelope.receiver,
            sent_at=envelope.sent_at,
            msg_id=metadata.msg_id,
            request_id=metadata.request_id,
            status=metadata.status,
            expire_at=metadata.expire_at,
            sealed_payload=self._seal_payload(owner_username, codec.envelope_type, envelope, payload),
        )

    def _build_envelope_from_timeline_row(
        self,
        owner_username: str,
        timeline_row: StorageRequiredEnvelopeTimelineRow,
    ) -> StorageRequiredEnvelope:
        envelope_type = EnvelopeType(timeline_row.envelope_type)
        codec = self._codec_registry.codec_for_type(envelope_type)
        payload = self._open_payload(owner_username, timeline_row, envelope_type)
        return codec.from_row(timeline_row, payload)

    def _seal_payload(
        self,
        owner_username: str,
        envelope_type: EnvelopeType,
        envelope: StorageRequiredEnvelope,
        payload: dict[str, Any],
    ) -> str:
        return self._cipher.seal_text(
            json.dumps(payload, separators=(",", ":")),
            context=self._field_context(
                owner_username=owner_username,
                envelope_type=envelope_type,
                sender=envelope.sender,
                receiver=envelope.receiver,
                sent_at=envelope.sent_at,
                msg_id=getattr(envelope, "msg_id", ""),
                request_id=getattr(envelope, "request_id", ""),
            ),
        )

    def _open_payload(
        self,
        owner_username: str,
        timeline_row: StorageRequiredEnvelopeTimelineRow,
        envelope_type: EnvelopeType,
    ) -> dict[str, Any]:
        payload = json.loads(
            self._cipher.open_text(
                timeline_row.sealed_payload,
                context=self._field_context(
                    owner_username=owner_username,
                    envelope_type=envelope_type,
                    sender=timeline_row.sender,
                    receiver=timeline_row.receiver,
                    sent_at=timeline_row.sent_at,
                    msg_id=timeline_row.msg_id or "",
                    request_id=timeline_row.request_id or "",
                ),
            )
        )
        if not isinstance(payload, dict):
            raise ValueError(f"Malformed payload for timeline entry {timeline_row.id}")
        return payload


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


def _chat_peer_username(owner_username: str, sender: str, receiver: str) -> str:
    if sender == owner_username and receiver == owner_username:
        return owner_username
    if sender == owner_username:
        return receiver
    return sender
