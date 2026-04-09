from __future__ import annotations

from datetime import datetime

from models.chat_message_status import ChatMessageStatus
from models.envelope import StorageRequiredEnvelope
from models.message_destruct_timer_option import MessageDestructTimerOption
from storage.envelope_store import (
    EnvelopeStore,
    ExpiredChatMessageEntry,
    StorageRequiredEnvelopeEntryPage,
)


class EnvelopeService:
    def __init__(self, envelope_store: EnvelopeStore | None = None) -> None:
        self._envelope_store = envelope_store or EnvelopeStore()

    def save_envelope(self, logged_in_username: str, envelope: StorageRequiredEnvelope) -> None:
        self._envelope_store.save_envelope(logged_in_username, envelope)

    def get_chat_page(
        self,
        logged_in_username: str,
        contact_username: str,
        *,
        limit: int = 50,
        before_timeline_id: int | None = None,
    ) -> StorageRequiredEnvelopeEntryPage:
        return self._envelope_store.get_chat_page(
            logged_in_username,
            contact_username,
            limit=limit,
            before_timeline_id=before_timeline_id,
        )

    def get_latest_destruct_timer_option(
        self,
        logged_in_username: str,
        contact_username: str,
    ) -> MessageDestructTimerOption:
        return self._envelope_store.get_latest_destruct_timer_option(logged_in_username, contact_username)

    def get_contacts_unread_counts(self, logged_in_username: str, contact_usernames: list[str]) -> dict[str, int]:
        return self._envelope_store.get_contacts_unread_counts(logged_in_username, contact_usernames)

    def get_next_chat_message_expire_at(
        self,
        logged_in_username: str,
        contact_username: str | None = None,
    ) -> datetime | None:
        return self._envelope_store.get_next_chat_message_expire_at(logged_in_username, contact_username)

    def delete_expired_chat_messages(
        self,
        logged_in_username: str,
        now: datetime,
        contact_username: str | None = None,
    ) -> list[ExpiredChatMessageEntry]:
        return self._envelope_store.delete_expired_chat_messages(logged_in_username, now, contact_username)

    def update_chat_message_status(
        self,
        logged_in_username: str,
        msg_id: str,
        status: ChatMessageStatus,
    ) -> bool:
        return self._envelope_store.update_chat_message_status(logged_in_username, msg_id, status)

    def mark_incoming_messages_as_read(
        self,
        logged_in_username: str,
        contact_username: str,
        visible_message_ids: list[str],
    ) -> list[str]:
        return self._envelope_store.mark_incoming_messages_as_read(
            logged_in_username,
            contact_username,
            visible_message_ids,
        )
