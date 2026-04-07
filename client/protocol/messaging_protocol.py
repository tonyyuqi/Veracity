from __future__ import annotations

from typing import Callable

from models.chat_message_status import ChatMessageStatus
from models.envelope import (
    BaseEnvelope,
    ChatMessageEnvelope,
    DestructTimerUpdateEnvelope,
    MessageRejectedEnvelope,
    ReadAckEnvelope,
    StorageRequiredEnvelope,
)
from network.messaging_api import MessagingAPI, SendPacketResult
from protocol.secure_messaging_protocol import SecureMessagingProtocol


class MessagingProtocol:
    """
    The messaging domain layer speaks in envelopes and message-level callbacks.
    Secure session establishment, packet serialization, and encryption are in `SecureMessagingProtocol`
    so this layer focuses on envelope semantics.
    """

    def __init__(
            self,
            logged_in_username: str,
            messaging_api: MessagingAPI | None = None,
            secure_messaging_protocol: SecureMessagingProtocol | None = None,
    ) -> None:
        self._logged_in_username = logged_in_username
        self._api = messaging_api or MessagingAPI(logged_in_username=logged_in_username)
        self._secure_messaging_protocol = secure_messaging_protocol or SecureMessagingProtocol(
            logged_in_username=logged_in_username,
            messaging_api=self._api,
        )

        self._incoming_message_callbacks: list[Callable[[str, ChatMessageEnvelope], None]] = []
        self._incoming_destruct_timer_update_callbacks: list[Callable[[str, DestructTimerUpdateEnvelope], None]] = []
        self._incoming_read_ack_callbacks: list[Callable[[str, ReadAckEnvelope], None]] = []
        self._incoming_message_rejected_callbacks: list[Callable[[str, MessageRejectedEnvelope], None]] = []
        self._message_status_callbacks: list[Callable[[str, ChatMessageStatus], None]] = []
        self._secure_messaging_protocol.subscribe_to_incoming_envelopes(self._on_incoming_envelope)
        self._api.subscribe_message_status_callback(self._on_network_message_status_changed)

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

    def create_recent_chat_for_contact_if_not_exists(self, username: str) -> None:
        self._api.create_recent_chat_for_contact_if_not_exists(username)

    # MARK: service layer interfaces

    def send_message(self, username: str, chat_message: ChatMessageEnvelope) -> SendPacketResult:
        return self.send_envelope(username, chat_message)

    def send_destruct_timer_update(self, username: str, new_destruct_timer: DestructTimerUpdateEnvelope) -> bool:
        return self._send_base_envelope(username, new_destruct_timer).submitted

    def send_envelope(self, username: str, envelope: StorageRequiredEnvelope) -> SendPacketResult:
        return self._send_base_envelope(username, envelope)

    def send_read_ack(self, username: str, read_ack: ReadAckEnvelope) -> bool:
        return self._send_base_envelope(username, read_ack).submitted

    def send_message_rejected(self, username: str, rejection: MessageRejectedEnvelope) -> bool:
        return self._send_base_envelope(username, rejection).submitted

    def _send_base_envelope(self, username: str, envelope: BaseEnvelope) -> SendPacketResult:
        return self._secure_messaging_protocol.send_envelope(username, envelope)

    def start_receiving_from_server(self) -> None:
        self._secure_messaging_protocol.start_receiving_from_server()

    # MARK: service layer callback registration

    def subscribe_to_incoming_messages(self, callback: Callable[[str, ChatMessageEnvelope], None]) -> None:
        if callback not in self._incoming_message_callbacks:
            self._incoming_message_callbacks.append(callback)

    def subscribe_to_incoming_destruct_timer_updates(self, callback: Callable[[str, DestructTimerUpdateEnvelope], None]) -> None:
        if callback not in self._incoming_destruct_timer_update_callbacks:
            self._incoming_destruct_timer_update_callbacks.append(callback)

    def subscribe_to_incoming_read_acks(self, callback: Callable[[str, ReadAckEnvelope], None]) -> None:
        if callback not in self._incoming_read_ack_callbacks:
            self._incoming_read_ack_callbacks.append(callback)

    def subscribe_to_incoming_message_status_updates(self, callback: Callable[[str, ChatMessageStatus], None]) -> None:
        if callback not in self._message_status_callbacks:
            self._message_status_callbacks.append(callback)

    def subscribe_to_incoming_message_rejections(self, callback: Callable[[str, MessageRejectedEnvelope], None]) -> None:
        if callback not in self._incoming_message_rejected_callbacks:
            self._incoming_message_rejected_callbacks.append(callback)

    # MARK: network layer event handlers

    def _on_incoming_envelope(self, username: str, envelope: BaseEnvelope) -> None:
        if isinstance(envelope, ChatMessageEnvelope):
            self._notify_incoming_message(username, envelope)
        elif isinstance(envelope, DestructTimerUpdateEnvelope):
            self._notify_incoming_destruct_timer_update(username, envelope)
        elif isinstance(envelope, ReadAckEnvelope):
            self._notify_incoming_read_ack(username, envelope)
        elif isinstance(envelope, MessageRejectedEnvelope):
            self._notify_incoming_message_rejected(username, envelope)

    def _on_network_message_status_changed(self, message_id: str, status: str | ChatMessageStatus) -> None:
        normalized_status = ChatMessageStatus(str(status))
        for callback in list(self._message_status_callbacks):
            callback(message_id, normalized_status)

    def _notify_incoming_message(self, username: str, message: ChatMessageEnvelope) -> None:
        for callback in list(self._incoming_message_callbacks):
            callback(username, message)

    def _notify_incoming_destruct_timer_update(self,username: str, timer_update: DestructTimerUpdateEnvelope) -> None:
        for callback in list(self._incoming_destruct_timer_update_callbacks):
            callback(username, timer_update)

    def _notify_incoming_read_ack(self, username: str, read_ack: ReadAckEnvelope) -> None:
        for callback in list(self._incoming_read_ack_callbacks):
            callback(username, read_ack)

    def _notify_incoming_message_rejected(self, username: str, rejection: MessageRejectedEnvelope) -> None:
        for callback in list(self._incoming_message_rejected_callbacks):
            callback(username, rejection)
