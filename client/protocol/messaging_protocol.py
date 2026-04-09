from __future__ import annotations

from typing import Callable

from models.envelope import (
    AcceptFriendRequestEnvelope,
    BaseEnvelope,
    CancelFriendRequestEnvelope,
    ChatMessageEnvelope,
    DeclineFriendRequestEnvelope,
    DeliveryAckEnvelope,
    DestructTimerUpdateEnvelope,
    FriendRequestEnvelope,
    MessageRejectedEnvelope,
    ReadAckEnvelope,
)
from network.messaging_api import MessagingAPI, SendPacketResult, TrustRecipientDeviceResult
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
        self._incoming_delivery_ack_callbacks: list[Callable[[str, DeliveryAckEnvelope], None]] = []
        self._incoming_destruct_timer_update_callbacks: list[Callable[[str, DestructTimerUpdateEnvelope], None]] = []
        self._incoming_read_ack_callbacks: list[Callable[[str, ReadAckEnvelope], None]] = []
        self._incoming_message_rejected_callbacks: list[Callable[[str, MessageRejectedEnvelope], None]] = []
        self._incoming_friend_request_callbacks: list[Callable[[str, FriendRequestEnvelope], None]] = []
        self._incoming_accept_friend_request_callbacks: list[Callable[[str, AcceptFriendRequestEnvelope], None]] = []
        self._incoming_decline_friend_request_callbacks: list[Callable[[str, DeclineFriendRequestEnvelope], None]] = []
        self._incoming_cancel_friend_request_callbacks: list[Callable[[str, CancelFriendRequestEnvelope], None]] = []
        self._incoming_envelope_dispatch: dict[type[BaseEnvelope], Callable[[str, BaseEnvelope], None]] = {
            ChatMessageEnvelope: self._notify_incoming_message,
            DeliveryAckEnvelope: self._notify_incoming_delivery_ack,
            DestructTimerUpdateEnvelope: self._notify_incoming_destruct_timer_update,
            ReadAckEnvelope: self._notify_incoming_read_ack,
            MessageRejectedEnvelope: self._notify_incoming_message_rejected,
            FriendRequestEnvelope: self._notify_incoming_friend_request,
            AcceptFriendRequestEnvelope: self._notify_incoming_accept_friend_request,
            DeclineFriendRequestEnvelope: self._notify_incoming_decline_friend_request,
            CancelFriendRequestEnvelope: self._notify_incoming_cancel_friend_request,
        }
        self._secure_messaging_protocol.subscribe_to_incoming_envelopes(self._on_incoming_envelope)

    # MARK: service layer interfaces

    def send_message(self, username: str, chat_message: ChatMessageEnvelope) -> SendPacketResult:
        return self._secure_messaging_protocol.send_envelope(username, chat_message)

    def send_delivery_ack(self, username: str, delivery_ack: DeliveryAckEnvelope) -> bool:
        return self._secure_messaging_protocol.send_envelope(username, delivery_ack).submitted

    def send_destruct_timer_update(self, username: str, new_destruct_timer: DestructTimerUpdateEnvelope) -> bool:
        return self._secure_messaging_protocol.send_envelope(username, new_destruct_timer).submitted

    def send_read_ack(self, username: str, read_ack: ReadAckEnvelope) -> bool:
        return self._secure_messaging_protocol.send_envelope(username, read_ack).submitted

    def send_message_rejected(self, username: str, rejection: MessageRejectedEnvelope) -> bool:
        return self._secure_messaging_protocol.send_envelope(username, rejection).submitted

    def send_friend_request(self, username: str, request: FriendRequestEnvelope) -> bool:
        return self._secure_messaging_protocol.send_envelope(username, request).submitted

    def send_accept_friend_request(self, username: str, acceptance: AcceptFriendRequestEnvelope) -> bool:
        return self._secure_messaging_protocol.send_envelope(username, acceptance).submitted

    def send_decline_friend_request(self, username: str, decline: DeclineFriendRequestEnvelope) -> bool:
        return self._secure_messaging_protocol.send_envelope(username, decline).submitted

    def send_cancel_friend_request(self, username: str, cancel: CancelFriendRequestEnvelope) -> bool:
        return self._secure_messaging_protocol.send_envelope(username, cancel).submitted

    def start_receiving_from_server(self) -> None:
        self._secure_messaging_protocol.start_receiving_from_server()

    def stop_receiving_from_server(self) -> None:
        self._secure_messaging_protocol.stop_receiving_from_server()

    def rebuild_session(self, username: str) -> bool:
        return self._secure_messaging_protocol.rebuild_session(username)

    def trust_recipient_device(self, username: str, device_id: str) -> TrustRecipientDeviceResult:
        return self._api.trust_recipient_device(username, device_id)

    # MARK: service layer callback registration

    def subscribe_to_incoming_messages(self, callback: Callable[[str, ChatMessageEnvelope], None]) -> None:
        if callback not in self._incoming_message_callbacks:
            self._incoming_message_callbacks.append(callback)

    def subscribe_to_incoming_delivery_acks(self, callback: Callable[[str, DeliveryAckEnvelope], None]) -> None:
        if callback not in self._incoming_delivery_ack_callbacks:
            self._incoming_delivery_ack_callbacks.append(callback)

    def subscribe_to_incoming_destruct_timer_updates(self, callback: Callable[[str, DestructTimerUpdateEnvelope], None]) -> None:
        if callback not in self._incoming_destruct_timer_update_callbacks:
            self._incoming_destruct_timer_update_callbacks.append(callback)

    def subscribe_to_incoming_read_acks(self, callback: Callable[[str, ReadAckEnvelope], None]) -> None:
        if callback not in self._incoming_read_ack_callbacks:
            self._incoming_read_ack_callbacks.append(callback)

    def subscribe_to_incoming_message_rejections(self, callback: Callable[[str, MessageRejectedEnvelope], None]) -> None:
        if callback not in self._incoming_message_rejected_callbacks:
            self._incoming_message_rejected_callbacks.append(callback)

    def subscribe_to_incoming_friend_requests(self, callback: Callable[[str, FriendRequestEnvelope], None]) -> None:
        if callback not in self._incoming_friend_request_callbacks:
            self._incoming_friend_request_callbacks.append(callback)

    def subscribe_to_incoming_accept_friend_requests(self, callback: Callable[[str, AcceptFriendRequestEnvelope], None]) -> None:
        if callback not in self._incoming_accept_friend_request_callbacks:
            self._incoming_accept_friend_request_callbacks.append(callback)

    def subscribe_to_incoming_decline_friend_requests(self, callback: Callable[[str, DeclineFriendRequestEnvelope], None]) -> None:
        if callback not in self._incoming_decline_friend_request_callbacks:
            self._incoming_decline_friend_request_callbacks.append(callback)

    def subscribe_to_incoming_cancel_friend_requests(self, callback: Callable[[str, CancelFriendRequestEnvelope], None]) -> None:
        if callback not in self._incoming_cancel_friend_request_callbacks:
            self._incoming_cancel_friend_request_callbacks.append(callback)

    # MARK: network layer event handlers

    def _on_incoming_envelope(self, username: str, envelope: BaseEnvelope) -> None:
        handler = self._incoming_envelope_dispatch.get(type(envelope))
        if handler is not None:
            handler(username, envelope)

    def _notify_incoming_message(self, username: str, message: ChatMessageEnvelope) -> None:
        for callback in list(self._incoming_message_callbacks):
            callback(username, message)

    def _notify_incoming_delivery_ack(self, username: str, delivery_ack: DeliveryAckEnvelope) -> None:
        for callback in list(self._incoming_delivery_ack_callbacks):
            callback(username, delivery_ack)

    def _notify_incoming_destruct_timer_update(self,username: str, timer_update: DestructTimerUpdateEnvelope) -> None:
        for callback in list(self._incoming_destruct_timer_update_callbacks):
            callback(username, timer_update)

    def _notify_incoming_read_ack(self, username: str, read_ack: ReadAckEnvelope) -> None:
        for callback in list(self._incoming_read_ack_callbacks):
            callback(username, read_ack)

    def _notify_incoming_message_rejected(self, username: str, rejection: MessageRejectedEnvelope) -> None:
        for callback in list(self._incoming_message_rejected_callbacks):
            callback(username, rejection)

    def _notify_incoming_friend_request(self, username: str, request: FriendRequestEnvelope) -> None:
        for callback in list(self._incoming_friend_request_callbacks):
            callback(username, request)

    def _notify_incoming_accept_friend_request(self, username: str, acceptance: AcceptFriendRequestEnvelope) -> None:
        for callback in list(self._incoming_accept_friend_request_callbacks):
            callback(username, acceptance)

    def _notify_incoming_decline_friend_request(self, username: str, decline: DeclineFriendRequestEnvelope) -> None:
        for callback in list(self._incoming_decline_friend_request_callbacks):
            callback(username, decline)

    def _notify_incoming_cancel_friend_request(self, username: str, cancel: CancelFriendRequestEnvelope) -> None:
        for callback in list(self._incoming_cancel_friend_request_callbacks):
            callback(username, cancel)
