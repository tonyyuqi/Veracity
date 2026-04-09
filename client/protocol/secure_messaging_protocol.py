from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from crypto.message_cipher import MessageCipher
from models.envelope import BaseEnvelope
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


class SecureMessagingProtocol:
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
        self._incoming_envelope_callbacks: list[Callable[[str, BaseEnvelope], None]] = []
        self._api.subscribe_incoming_packet_callback(self._on_network_packet_received)

    def send_envelope(self, username: str, envelope: BaseEnvelope) -> SendPacketResult:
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

    def subscribe_to_incoming_envelopes(self, callback: Callable[[str, BaseEnvelope], None]) -> None:
        if callback not in self._incoming_envelope_callbacks:
            self._incoming_envelope_callbacks.append(callback)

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
        self._x3dh_protocol.confirm_session(username)
        for callback in list(self._incoming_envelope_callbacks):
            callback(username, envelope)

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
            return self._resolve_x3dh_init_packet(username, packet)
        if isinstance(packet, MessagePacket):
            shared_key = self._x3dh_protocol.get_shared_key(username)
            if shared_key is None:
                return None
            return InboundPacket(shared_key=shared_key, sealed_message=packet.sealed_message)
        raise TypeError(f"Unsupported packet type: {type(packet)!r}")

    def _resolve_x3dh_init_packet(self, username: str, packet: MessageWithX3DHInitPacket) -> InboundPacket:
        existing_key = self._x3dh_protocol.get_shared_key(username)
        if existing_key is None:
            shared_key = self._x3dh_protocol.establish_inbound_session(username, packet)
            return InboundPacket(shared_key=shared_key, sealed_message=packet.sealed_message)
        # Session exists. Do we also have a pending outbound init to this peer?
        # If not -> session is established (confirmed or inbound-accepted) -> use existing key.
        # If yes -> simultaneous initiation -> tiebreak.
        if self._x3dh_protocol.unacked_init_packet(username) is None:
            return InboundPacket(shared_key=existing_key, sealed_message=packet.sealed_message)

        # Simultaneous initiation: lexicographically lower username's outbound wins.
        if self._logged_in_username < username:
            return InboundPacket(shared_key=existing_key, sealed_message=packet.sealed_message)
        shared_key = self._x3dh_protocol.establish_inbound_session(username, packet)
        return InboundPacket(shared_key=shared_key, sealed_message=packet.sealed_message)
