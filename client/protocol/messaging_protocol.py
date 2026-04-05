from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from crypto.message_cipher import MessageCipher
from models.chat_message_status import ChatMessageStatus
from models.envelope import BaseEnvelope, ChatMessageEnvelope, DestructTimerUpdateEnvelope, ReadAckEnvelope, StorageRequiredEnvelope
from network.devices_api import DevicesAPI
from network.messaging_api import MessagingAPI, SendPacketResult
from protocol.conversation_protocol import ConversationProtocol
from protocol.envelope_protocol import EnvelopeProtocol
from protocol.messaging_packet_protocol import MessagePacket, MessageWithX3DHInitPacket, MessagingPacketProtocol
from protocol.x3dh_protocol import X3DHOutboundSession, X3DHProtocol
from storage.access_token_store import AccessTokenStore
from storage.identity_key_store import IdentityKeyStore
from storage.prekey_store import PreKeyStore
from storage.session_key_store import SessionKeyStore


@dataclass(frozen=True, slots=True)
class InboundPacket:
    shared_key: bytes
    sealed_message: str


class MessagingProtocol:
    """
    Service calls the protocol layer for domain operations (getting contacts, sending messages, etc.)
    Network pushes raw data (or encrypted data packet) to the protocol layer via callbacks.
    Protocol transforms data in both directions so the service and network layers are decoupled.
    """

    def __init__(
            self,
            logged_in_username: str,
            conversation_protocol: ConversationProtocol | None = None,
            envelope_protocol: EnvelopeProtocol | None = None,
            messaging_api: MessagingAPI | None = None,
            x3dh_packet_protocol: MessagingPacketProtocol | None = None,
            x3dh_protocol: X3DHProtocol | None = None,
            devices_api: DevicesAPI | None = None,
            identity_store: IdentityKeyStore | None = None,
            prekey_store: PreKeyStore | None = None,
            session_key_store: SessionKeyStore | None = None,
            access_token_store: AccessTokenStore | None = None,
    ) -> None:
        self._logged_in_username = logged_in_username
        self._conversation_protocol = conversation_protocol or ConversationProtocol(logged_in_username)
        self._envelope_protocol = envelope_protocol or EnvelopeProtocol()
        self._api = messaging_api or MessagingAPI(logged_in_username=logged_in_username)
        self._network_packet_protocol = x3dh_packet_protocol or MessagingPacketProtocol()
        self._x3dh_protocol = x3dh_protocol or X3DHProtocol(
            logged_in_username=logged_in_username,
            devices_api=devices_api or DevicesAPI(),
            identity_store=identity_store or IdentityKeyStore(),
            prekey_store=prekey_store or PreKeyStore(),
            session_key_store=session_key_store or SessionKeyStore(),
            access_token_store=access_token_store or AccessTokenStore(),
        )

        self._incoming_message_callbacks: list[Callable[[str, ChatMessageEnvelope], None]] = []
        self._incoming_destruct_timer_update_callbacks: list[Callable[[str, DestructTimerUpdateEnvelope], None]] = []
        self._incoming_read_ack_callbacks: list[Callable[[str, ReadAckEnvelope], None]] = []
        self._message_status_callbacks: list[Callable[[str, ChatMessageStatus], None]] = []
        self._api.subscribe_incoming_packet_callback(self._on_network_packet_received)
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

    def _send_base_envelope(self, username: str, envelope: BaseEnvelope) -> SendPacketResult:
        raw_envelope = self._envelope_protocol.serialize_envelope(envelope)
        session = self._x3dh_protocol.ensure_outbound_session(username)
        sealed_envelope = MessageCipher(
            session.shared_key,
            conversation_id=self._conversation_protocol.conversation_id(username),
        ).encrypt(raw_envelope)
        packet = self._serialize_packet(session, sealed_envelope)
        return self._api.send_packet_to_contact(username, packet)

    def start_receiving_from_server(self) -> None:
        self._api.start_receiving_from_server()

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

    # MARK: network layer event handlers

    def _on_network_packet_received(self, username: str, raw: str) -> None:
        packet = self._network_packet_protocol.deserialize_packet(raw)
        if packet is None:
            return
        inbound_packet = self._resolve_incoming_packet(username, packet)
        if inbound_packet is None:
            return
        raw_envelope = MessageCipher(
            inbound_packet.shared_key,
            conversation_id=self._conversation_protocol.conversation_id(username),
        ).decrypt(inbound_packet.sealed_message)

        envelope = self._envelope_protocol.deserialize_envelope(raw_envelope)
        if isinstance(envelope, ChatMessageEnvelope):
            self._notify_incoming_message(username, envelope)
        elif isinstance(envelope, DestructTimerUpdateEnvelope):
            self._notify_incoming_destruct_timer_update(username, envelope)
        elif isinstance(envelope, ReadAckEnvelope):
            self._notify_incoming_read_ack(username, envelope)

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

    def _serialize_packet(self, session: X3DHOutboundSession, sealed_message: str) -> str:
        if session.init_packet_metadata is None:
            return self._network_packet_protocol.serialize_message_packet(MessagePacket(sealed_message=sealed_message))
        return self._network_packet_protocol.serialize_x3dh_init_packet(
            MessageWithX3DHInitPacket(
                ik_pub_initiator=session.init_packet_metadata.ik_pub_initiator,
                ek_pub_initiator=session.init_packet_metadata.ek_pub_initiator,
                spk_id_responder=session.init_packet_metadata.spk_id_responder,
                opk_id_responder=session.init_packet_metadata.opk_id_responder,
                sealed_message=sealed_message,
            )
        )

    def _resolve_incoming_packet(self, username: str, packet: MessagePacket) -> InboundPacket | None:
        if isinstance(packet, MessageWithX3DHInitPacket):
            shared_key = self._x3dh_protocol.establish_inbound_session(username, packet)
            return InboundPacket(shared_key=shared_key, sealed_message=packet.sealed_message)
        if isinstance(packet, MessagePacket):
            shared_key = self._x3dh_protocol.get_shared_key(username)
            if shared_key is None:
                return None
            return InboundPacket(shared_key=shared_key, sealed_message=packet.sealed_message)
        raise TypeError(f"Unsupported packet type: {type(packet)!r}")
