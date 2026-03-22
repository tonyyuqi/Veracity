from datetime import datetime
from typing import Callable

from models.any_message import AnyMessage, AnyMessageType
from models.message_destruct_timer_option import MessageDestructTimerOption
from network.messaging_api import MessagingAPI
from utils.datetime_utils import DatetimeUtils


class MessagingProtocol:
    """
    Service calls the protocol layer for domain operations (getting contacts, sending messages, etc.)
    Network pushes raw data (or encrypted data packet) to the protocol layer via callbacks.
    Protocol transforms data in both directions so the service and network layers are decoupled.
    """

    def __init__(self, logged_in_username: str, messaging_api: MessagingAPI | None = None) -> None:
        self._logged_in_username = logged_in_username
        self._api = messaging_api or MessagingAPI()

        self._destruct_timer_option_by_username: dict[str, MessageDestructTimerOption] = {}

        self._incoming_message_callbacks: list[Callable[[str, AnyMessage], None]] = []
        self._message_status_callbacks: list[Callable[[str, str], None]] = []
        self._destruct_timer_callbacks: list[Callable[[str, MessageDestructTimerOption], None]] = []

        self._api.subscribe_incoming_message_callback(self._on_network_message_received)
        self._api.subscribe_message_status_callback(self._on_network_message_status_changed)
        self._api.subscribe_message_destruct_timer_callback(self._on_network_destruct_timer_updated)

    # service layer query interface

    def get_conversation_data(self) -> dict[str, dict[str, object]]:
        return self._api.request_conversation_data_from_server()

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

    def get_contact_name(self, username: str) -> str:
        return self._api.request_contact_name_by_username_from_server(username) or username

    def get_contacts_unread_counts(self, contact_usernames: list[str]) -> dict[str, int]:
        return self._api.request_contacts_unread_counts_from_server(contact_usernames)

    def has_contact(self, username: str) -> bool:
        return self._api.request_has_contact_from_server(username)

    def get_friend_requests(self) -> list[str]:
        return self._api.request_friend_requests_from_server()

    def get_chat_messages(self, contact_username: str) -> list[AnyMessage]:
        raw_items = self._api.request_contact_messages_by_username_from_server(contact_username)
        messages: list[AnyMessage] = []
        for item in raw_items:
            item_type = str(item.get("type", ""))
            if item_type in {"message", "destruct_timer_update"}:
                messages.append(self._dict_to_any_message(item, contact_username))
        return messages

    def get_destruct_timer_option(self, username: str) -> MessageDestructTimerOption:
        return self._destruct_timer_option_by_username.get(username, MessageDestructTimerOption.OFF)

    def create_recent_chat_for_contact_if_not_exists(self, username: str) -> None:
        self._api.create_recent_chat_for_contact_if_not_exists(username)

    # MARK: service layer interfaces

    def send_message(self, contact_username: str, message_text: str) -> None:
        self._api.request_send_message_to_contact_on_server(contact_username, message_text)

    def append_destruct_timer_update(self, contact_username: str, option: MessageDestructTimerOption) -> None:
        self._api.request_append_destruct_timer_update_to_contact_on_server(contact_username, option.ttl_seconds)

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

    def subscribe_to_incoming_messages(self, callback: Callable[[str, AnyMessage], None]) -> None:
        if callback not in self._incoming_message_callbacks:
            self._incoming_message_callbacks.append(callback)

    def subscribe_to_message_status_changes(self, callback: Callable[[str, str], None]) -> None:
        if callback not in self._message_status_callbacks:
            self._message_status_callbacks.append(callback)

    def subscribe_to_destruct_timer_updates(self, callback: Callable[[str, MessageDestructTimerOption], None]) -> None:
        if callback not in self._destruct_timer_callbacks:
            self._destruct_timer_callbacks.append(callback)

    # MARK: network layer event handlers

    def _on_network_message_received(self, username: str, raw: dict[str, object]) -> None:
        message = self._dict_to_any_message(raw, username)
        for callback in list(self._incoming_message_callbacks):
            callback(username, message)

    def _on_network_message_status_changed(self, message_id: str, status: str) -> None:
        for callback in list(self._message_status_callbacks):
            callback(message_id, status)

    def _on_network_destruct_timer_updated(self, username: str, ttl: int | None) -> None:
        option = MessageDestructTimerOption.from_ttl_seconds(ttl)
        self._destruct_timer_option_by_username[username] = option
        for callback in list(self._destruct_timer_callbacks):
            callback(username, option)

    # MARK: data transformation

    def _dict_to_any_message(self, item: dict[str, object], contact_username: str) -> AnyMessage:
        sent_at = DatetimeUtils.parse_iso_datetime_or_none(str(item.get("sent_at", ""))) or datetime.now()
        item_type_str = str(item.get("type", ""))

        if item_type_str == "message":
            is_outgoing = bool(item.get("is_outgoing", False))
            sent_from = self._logged_in_username if is_outgoing else contact_username
            receiver = contact_username if is_outgoing else self._logged_in_username
            raw_ttl = item.get("ttl")
            return AnyMessage(
                type=AnyMessageType.MESSAGE,
                sent_from=sent_from,
                sent_at=sent_at,
                receiver=receiver,
                seq=0,
                ttl=MessageDestructTimerOption.from_ttl_seconds(int(raw_ttl)) if raw_ttl is not None else None,
                is_seen=item.get("status") == "Read" or bool(item.get("is_seen", False)),
                data_payload={
                    "text": str(item.get("text", "")),
                    "message_id": str(item.get("message_id", "")),
                },
            )

        raw_ttl = item.get("ttl")
        return AnyMessage(
            type=AnyMessageType(item_type_str),
            sent_from="",
            sent_at=sent_at,
            receiver="",
            seq=0,
            ttl=MessageDestructTimerOption.from_ttl_seconds(int(raw_ttl)) if raw_ttl is not None else None,
        )
