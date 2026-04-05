from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from crypto.message_cipher import MessageCipher
from models.envelope import ChatMessageEnvelope
from models.message_destruct_timer_option import MessageDestructTimerOption
from network.devices_api import DevicesAPI
from network.messaging_api import MessagingAPI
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

    def send_message(self, username: str, chat_message: ChatMessageEnvelope) -> None:
        raw_envelope = self._envelope_protocol.serialize_envelope(chat_message)
        session = self._x3dh_protocol.ensure_outbound_session(username)
        sealed_envelope = MessageCipher(
            session.shared_key,
            conversation_id=self._conversation_protocol.conversation_id(username),
        ).encrypt(raw_envelope)
        packet = self._serialize_packet(session, sealed_envelope)
        self._api.send_packet_to_contact(username, packet)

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
        chat_message = self._envelope_protocol.deserialize_envelope(raw_envelope)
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
