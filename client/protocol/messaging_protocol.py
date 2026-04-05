from typing import Callable

from models.envelope import ChatMessageEnvelope
from models.message_destruct_timer_option import MessageDestructTimerOption
from network.messaging_api import MessagingAPI
from protocol.envelope_protocol import EnvelopeProtocol


class MessagingProtocol:
    """
    Service calls the protocol layer for domain operations (getting contacts, sending messages, etc.)
    Network pushes raw data (or encrypted data packet) to the protocol layer via callbacks.
    Protocol transforms data in both directions so the service and network layers are decoupled.
    """

    def __init__(
            self,
            logged_in_username: str,
            envelope_protocol: EnvelopeProtocol | None = None,
            messaging_api: MessagingAPI | None = None
    ) -> None:
        self._logged_in_username = logged_in_username
        self._envelope_protocol = envelope_protocol or EnvelopeProtocol()
        self._api = messaging_api or MessagingAPI(logged_in_username=logged_in_username)

        self._destruct_timer_option_by_username: dict[str, MessageDestructTimerOption] = {}

        self._incoming_message_callbacks: list[Callable[[str, ChatMessageEnvelope], None]] = []
        self._message_status_callbacks: list[Callable[[str, str], None]] = []
        self._destruct_timer_callbacks: list[Callable[[str, MessageDestructTimerOption], None]] = []

        self._api.subscribe_incoming_message_callback(self._on_network_message_received)
        self._api.subscribe_message_status_callback(self._on_network_message_status_changed)
        self._api.subscribe_message_destruct_timer_callback(self._on_network_destruct_timer_updated)

    # service layer query interface

    def get_contact_usernames(self, filter_text: str = "") -> list[str]:
        conversation_data = self._api.request_conversation_data_from_server()
        normalized_filter = filter_text.lower()
        if not normalized_filter or normalized_filter.isspace():
            return list(conversation_data.keys())

        filtered_usernames: list[str] = []
        for username, contact_payload in conversation_data.items():
            if not isinstance(contact_payload, dict):
                continue
            contact_name = str(contact_payload.get("name", username))
            if (
                normalized_filter in username.lower()
                or normalized_filter in contact_name.lower()
            ):
                filtered_usernames.append(username)
        return filtered_usernames

    def get_contacts_unread_counts(self, contact_usernames: list[str]) -> dict[str, int]:
        return {}

    def get_friend_requests(self) -> list[str]:
        return self._api.request_friend_requests_from_server()

    def get_destruct_timer_option(self, username: str) -> MessageDestructTimerOption:
        return self._destruct_timer_option_by_username.get(username, MessageDestructTimerOption.OFF)

    def create_recent_chat_for_contact_if_not_exists(self, username: str) -> None:
        self._api.create_recent_chat_for_contact_if_not_exists(username)

    # MARK: service layer interfaces

    def send_message(self, contact_username: str, chat_message: ChatMessageEnvelope) -> None:
        # TODO: encryption
        self._api.send_packet_to_contact(contact_username, self._envelope_protocol.serialize_envelope(chat_message))

    def set_destruct_timer_option(self, username: str, option: MessageDestructTimerOption) -> bool:
        current_option = self._destruct_timer_option_by_username.get(username, MessageDestructTimerOption.OFF)
        if option == current_option:
            return False
        self._destruct_timer_option_by_username[username] = option
        self._api.request_append_destruct_timer_update_to_contact_on_server(username, option.ttl_seconds)
        return True

    def start_receiving(self) -> None:
        self._api.start_receiving_incoming_messages()

    # MARK: service layer callback registration

    def subscribe_to_incoming_messages(self, callback: Callable[[str, ChatMessageEnvelope], None]) -> None:
        if callback not in self._incoming_message_callbacks:
            self._incoming_message_callbacks.append(callback)

    def subscribe_to_message_status_changes(self, callback: Callable[[str, str], None]) -> None:
        if callback not in self._message_status_callbacks:
            self._message_status_callbacks.append(callback)

    def subscribe_to_destruct_timer_updates(self, callback: Callable[[str, MessageDestructTimerOption], None]) -> None:
        if callback not in self._destruct_timer_callbacks:
            self._destruct_timer_callbacks.append(callback)

    # MARK: network layer event handlers

    def _on_network_message_received(self, username: str, raw: str) -> None:
        # TODO: decryption
        chat_message = self._envelope_protocol.deserialize_envelope(raw)
        if isinstance(chat_message, ChatMessageEnvelope):
            for callback in list(self._incoming_message_callbacks):
                callback(username, chat_message)

    def _on_network_message_status_changed(self, message_id: str, status: str) -> None:
        for callback in list(self._message_status_callbacks):
            callback(message_id, status)

    def _on_network_destruct_timer_updated(self, username: str, ttl: int | None) -> None:
        option = MessageDestructTimerOption(ttl)
        self._destruct_timer_option_by_username[username] = option
        for callback in list(self._destruct_timer_callbacks):
            callback(username, option)
