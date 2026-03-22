from datetime import datetime
from typing import Callable

from configs import Configs
from models.any_message import AnyMessage, AnyMessageType
from models.message_destruct_timer_option import MessageDestructTimerOption
from protocol.messaging_protocol import MessagingProtocol


class MessagingService:
    def __init__(self, logged_in_username: str = "", protocol: MessagingProtocol = None) -> None:
        self._logged_in_username = logged_in_username
        self._protocol = protocol or MessagingProtocol(logged_in_username)

    # MARK: controller layer query interfaces

    def get_recent_contact_usernames(self, filter_text: str = "") -> list[str]:
        return self._protocol.get_contact_usernames(filter_text)

    def get_contacts_unread_counts(self, contact_usernames: list[str]) -> dict[str, int]:
        if not contact_usernames:
            return {}
        return self._protocol.get_contacts_unread_counts(contact_usernames)

    def has_recent_chat(self, username: str) -> bool:
        return self._protocol.has_contact(username)

    def can_send_message(self, message_text: str) -> bool:
        return bool(message_text) and not message_text.isspace()

    def get_contact_last_seen_at(self, contact_username: str) -> datetime:
        # TODO: fetch selected contact last-seen datetime from local database AND server
        if not contact_username:
            return datetime.now()
        return datetime.now()

    def get_contact_chat_items(self, contact_username: str) -> list[AnyMessage]:
        if not contact_username:
            return []
        messages = self._protocol.get_chat_messages(contact_username)
        return self._build_chat_items_with_timestamps(messages)

    def get_self_destruct_timer_option_for_contact(self, contact_username: str) -> MessageDestructTimerOption:
        if not contact_username:
            return MessageDestructTimerOption.OFF
        return self._protocol.get_destruct_timer_option(contact_username)

    def create_recent_chat_for_contact_if_not_exists(self, username: str) -> None:
        if not username:
            return
        self._protocol.create_recent_chat_for_contact_if_not_exists(username)

    # MARK: controller layer command interfaces

    def send_message_to_contact(self, contact_username: str, message_text: str) -> None:
        if not contact_username or not self.can_send_message(message_text):
            return
        self._protocol.send_message(contact_username, message_text)

    def set_self_destruct_timer_option_for_contact(
        self, contact_username: str, selected_option: MessageDestructTimerOption
    ) -> None:
        if not contact_username:
            return
        self._protocol.set_destruct_timer_option(contact_username, selected_option)

    def start_receiving_incoming_messages(self) -> None:
        self._protocol.start_receiving()

    # MARK: controller layer callback registration

    def subscribe_to_incoming_messages(self, callback: Callable[[str, AnyMessage], None]) -> None:
        self._protocol.subscribe_to_incoming_messages(callback)

    def subscribe_to_message_status_updates(self, callback: Callable[[str, str], None]) -> None:
        self._protocol.subscribe_to_message_status_changes(callback)

    def subscribe_to_message_destruct_timer_updates(self, callback: Callable[[str, MessageDestructTimerOption], None]) -> None:
        self._protocol.subscribe_to_destruct_timer_updates(callback)

    # MARK: helpers

    def _build_chat_items_with_timestamps(self, messages: list[AnyMessage]) -> list[AnyMessage]:
        chat_items: list[AnyMessage] = []
        previous_sent_at: datetime | None = None

        for message in messages:
            current_sent_at = message.sent_at

            if previous_sent_at is None:
                chat_items.append(AnyMessage(
                    type=AnyMessageType.TIMESTAMP, sent_from="", sent_at=current_sent_at, receiver="", seq=0,
                ))
            elif current_sent_at - previous_sent_at >= Configs.CHAT_TIMESTAMP_INSERTION_THRESHOLD:
                chat_items.append(AnyMessage(
                    type=AnyMessageType.TIMESTAMP, sent_from="", sent_at=current_sent_at, receiver="", seq=0,
                ))

            chat_items.append(message)
            previous_sent_at = current_sent_at

        return chat_items
