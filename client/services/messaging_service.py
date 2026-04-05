from datetime import datetime
from typing import Callable
from uuid import uuid4

from configs import Configs
from models.envelope import BaseEnvelope, ChatMessageEnvelope, TimestampEnvelope, StorageRequiredEnvelope
from models.message_destruct_timer_option import MessageDestructTimerOption
from protocol.messaging_protocol import MessagingProtocol
from storage.envelope_store import EnvelopeStore
from storage.recent_contact_store import RecentContactStore


class MessagingService:
    def __init__(
        self,
        logged_in_username: str = "",
        messaging_protocol: MessagingProtocol | None = None,
        envelope_store: EnvelopeStore | None = None,
        recent_contact_store: RecentContactStore | None = None,
    ) -> None:
        self._logged_in_username = logged_in_username
        self._messaging_protocol = messaging_protocol or MessagingProtocol(logged_in_username)
        self._envelope_store = envelope_store or EnvelopeStore()
        self._recent_contact_store = recent_contact_store or RecentContactStore()
        self._recent_contact_usernames: set[str] = set()
        self._messaging_protocol.subscribe_to_incoming_messages(self._save_incoming_message_to_local_database)

    # MARK: controller layer query interfaces

    def retrieve_all_recent_contact_usernames(self) -> None:
        self._recent_contact_usernames = self._recent_contact_store.all_recent_contact_usernames(self._logged_in_username)

    def get_recent_contact_usernames(self, filter_text: str = "") -> set[str]:
        if not filter_text:
            return set(self._recent_contact_usernames)
        else:
            return {
                username
                for username in self._recent_contact_usernames
                if filter_text.lower() in username.lower()
            }

    def get_contacts_unread_counts(self, contact_usernames: list[str]) -> dict[str, int]:
        if not contact_usernames:
            return {}
        return self._messaging_protocol.get_contacts_unread_counts(contact_usernames)

    def has_recent_chat(self, username: str) -> bool:
        return username.strip() in self._recent_contact_usernames

    def can_send_message(self, message_text: str) -> bool:
        return bool(message_text) and not message_text.isspace()

    def get_contact_last_seen_at(self, username: str) -> datetime:
        # TODO: fetch selected contact last-seen datetime from local database OR server [further discussion required]
        return datetime.now()

    def get_contact_chat_items(self, username: str) -> list[BaseEnvelope]:
        if not username or username.isspace():
            return []
        owner_username = self._logged_in_username.strip()
        normalized_username = username.strip()
        if not owner_username or not normalized_username:
            return []

        all_messages = self._envelope_store.all_envelopes(owner_username)
        if normalized_username == owner_username:
            messages = [
                message for message in all_messages
                if message.sender == owner_username and message.receiver == owner_username
            ]
        else:
            messages = [
                message for message in all_messages
                if (
                    (message.sender == owner_username and message.receiver == normalized_username)
                    or (message.sender == normalized_username and message.receiver == owner_username)
                )
            ]
        messages.sort(key=lambda message: message.sent_at)
        return self._build_chat_items_with_timestamps(messages)

    def get_self_destruct_timer_option_for_contact(self, username: str) -> MessageDestructTimerOption:
        if not username:
            return MessageDestructTimerOption.OFF
        return self._messaging_protocol.get_destruct_timer_option(username)

    # MARK: controller layer command interfaces

    def send_message_to_contact(self, contact_username: str, message_text: str) -> None:
        if not contact_username or not self.can_send_message(message_text):
            return
        normalized_username = contact_username.strip()
        message = ChatMessageEnvelope(
            sender=self._logged_in_username,
            receiver=normalized_username,
            msg_id=str(uuid4()),
            sent_at=datetime.now(),
            message_text=message_text,
            ttl=None,
            expire_at=None,
            is_seen=False,
        )
        self._envelope_store.save_envelope(self._logged_in_username, message)
        self._recent_contact_store.upsert_recent_contact(self._logged_in_username, normalized_username)
        self._recent_contact_usernames.add(normalized_username)
        if normalized_username == self._logged_in_username:
            return
        self._messaging_protocol.send_message(normalized_username, message)

    def add_temporary_recent_chat(self, username: str) -> None:
        normalized_username = username.strip()
        if not normalized_username or normalized_username in self._recent_contact_usernames:
            return
        self._recent_contact_usernames.add(normalized_username)

    def set_self_destruct_timer_option_for_contact(
        self, contact_username: str, selected_option: MessageDestructTimerOption
    ) -> None:
        if not contact_username:
            return
        self._messaging_protocol.set_destruct_timer_option(contact_username, selected_option)

    def start_receiving_incoming_messages(self) -> None:
        self._messaging_protocol.start_receiving()

    def _save_incoming_message_to_local_database(self, username: str, message: ChatMessageEnvelope) -> None:
        normalized_username = username.strip()
        if not normalized_username:
            return
        self._envelope_store.save_envelope(self._logged_in_username, message)
        self._recent_contact_store.upsert_recent_contact(self._logged_in_username, normalized_username)
        self._recent_contact_usernames.add(normalized_username)


    # MARK: controller layer callback registration

    def subscribe_to_incoming_messages(self, callback: Callable[[str, ChatMessageEnvelope], None]) -> None:
        self._messaging_protocol.subscribe_to_incoming_messages(callback)

    def subscribe_to_message_status_updates(self, callback: Callable[[str, str], None]) -> None:
        self._messaging_protocol.subscribe_to_message_status_changes(callback)

    def subscribe_to_message_destruct_timer_updates(self, callback: Callable[[str, MessageDestructTimerOption], None]) -> None:
        self._messaging_protocol.subscribe_to_destruct_timer_updates(callback)

    # MARK: helpers

    def _build_chat_items_with_timestamps(self, messages: list[StorageRequiredEnvelope]) -> list[BaseEnvelope]:
        chat_items: list[BaseEnvelope] = []
        previous_sent_at: datetime | None = None

        for message in messages:
            current_sent_at = message.sent_at
            if (previous_sent_at is None) or (current_sent_at - previous_sent_at >= Configs.CHAT_TIMESTAMP_INSERTION_THRESHOLD):
                chat_items.append(TimestampEnvelope(
                    timestamp=current_sent_at,
                ))
            chat_items.append(message)
            previous_sent_at = current_sent_at

        return chat_items
