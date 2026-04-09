"""
Secure messaging protocol layer: Double Ratchet encryption over X3DH sessions.

This module sits between the envelope/serialization layer above and the
network transport layer below.  It manages per-peer Double Ratchet ciphers,
handles session initialization (from X3DH), and provides session reset
when ratchet state is corrupted or the peer re-initiates.

Send path:
    serialize envelope → get/create cipher → encrypt → persist state (on success) → send

Receive path:
    receive → deserialize packet → get/create cipher → decrypt (try existing,
    fallback to re-init on X3DH init packets) → persist state → deserialize envelope
"""

from __future__ import annotations

import base64
import logging
import threading
from collections import defaultdict
from typing import Callable

from crypto.double_ratchet import (
    DoubleRatchetCipher,
    RatchetDecryptError,
    ratchet_init_alice,
    ratchet_init_bob,
)
from models.envelope import BaseEnvelope
from network.devices_api import DevicesAPI
from network.messaging_api import MessagingAPI, SendPacketResult
from protocol.envelope_protocol import EnvelopeProtocol
from protocol.messaging_packet_protocol import MessagePacket, MessageWithX3DHInitPacket, MessagingPacketProtocol
from protocol.x3dh_protocol import X3DHOutboundSession, X3DHProtocol
from storage.access_token_store import AccessTokenStore
from storage.identity_key_store import IdentityKeyStore
from storage.peer_identity_store import PeerIdentityStore
from storage.prekey_store import PreKeyStore
from storage.ratchet_state_store import RatchetStateStore
from storage.session_key_store import SessionKeyStore

logger = logging.getLogger(__name__)


class SecureMessagingProtocol:
    def __init__(
        self,
        logged_in_username: str,
        envelope_protocol: EnvelopeProtocol | None = None,
        messaging_api: MessagingAPI | None = None,
        packet_protocol: MessagingPacketProtocol | None = None,
        x3dh_protocol: X3DHProtocol | None = None,
        devices_api: DevicesAPI | None = None,
        identity_store: IdentityKeyStore | None = None,
        prekey_store: PreKeyStore | None = None,
        session_key_store: SessionKeyStore | None = None,
        access_token_store: AccessTokenStore | None = None,
        ratchet_store: RatchetStateStore | None = None,
        peer_identity_store: PeerIdentityStore | None = None,
    ) -> None:
        self._logged_in_username = logged_in_username
        self._envelope_protocol = envelope_protocol or EnvelopeProtocol()
        self._api = messaging_api or MessagingAPI(logged_in_username=logged_in_username)
        self._packet_protocol = packet_protocol or MessagingPacketProtocol()
        self._identity_store = identity_store or IdentityKeyStore()
        self._session_key_store = session_key_store or SessionKeyStore()
        self._ratchet_store = ratchet_store or RatchetStateStore()
        self._peer_identity_store = peer_identity_store or PeerIdentityStore()
        self._x3dh_protocol = x3dh_protocol or X3DHProtocol(
            logged_in_username=logged_in_username,
            devices_api=devices_api or DevicesAPI(),
            identity_store=self._identity_store,
            prekey_store=prekey_store or PreKeyStore(),
            session_key_store=self._session_key_store,
            access_token_store=access_token_store or AccessTokenStore(),
            peer_identity_store=self._peer_identity_store,
        )
        self._ciphers: dict[str, DoubleRatchetCipher] = {}
        self._peer_locks: defaultdict[str, threading.Lock] = defaultdict(threading.Lock)
        self._incoming_envelope_callbacks: list[Callable[[str, BaseEnvelope], None]] = []
        self._api.subscribe_incoming_packet_callback(self._on_network_packet_received)

    # ── Public API ──────────────────────────────────────────────────

    def send_envelope(self, username: str, envelope: BaseEnvelope) -> SendPacketResult:
        raw_envelope = self._envelope_protocol.serialize_envelope(envelope)
        try:
            session = self._x3dh_protocol.ensure_outbound_session(username)
            with self._peer_locks[username]:
                cipher = self._get_or_create_cipher_for_send(username, session)
                sealed = cipher.encrypt(raw_envelope)
                packet = self._serialize_packet(session, sealed)
                result = self._api.send_packet_to_contact(username, packet)
                if result.submitted:
                    self._persist_cipher(username, cipher)
                else:
                    self._ciphers.pop(username, None)
            return result
        except Exception as exc:
            logger.warning("Failed to send envelope to %s: %s", username, exc)
            self._ciphers.pop(username, None)
            return SendPacketResult(submitted=False)

    def start_receiving_from_server(self) -> None:
        self._api.start_receiving_from_server()

    def stop_receiving_from_server(self) -> None:
        self._api.stop_receiving_from_server()

    def subscribe_to_incoming_envelopes(self, callback: Callable[[str, BaseEnvelope], None]) -> None:
        if callback not in self._incoming_envelope_callbacks:
            self._incoming_envelope_callbacks.append(callback)

    def rebuild_session(self, username: str) -> bool:
        self.reset_peer_session(username)
        try:
            self._x3dh_protocol.ensure_outbound_session(username)
            return True
        except Exception as exc:
            logger.warning("Failed to rebuild outbound session for %s: %s", username, exc)
            return False

    def reset_peer_session(self, username: str) -> None:
        self._ciphers.pop(username, None)
        self._ratchet_store.delete(self._logged_in_username, username)
        self._x3dh_protocol.reset_peer_session(username)

    # ── Receive path ────────────────────────────────────────────────

    def _on_network_packet_received(self, username: str, raw: str) -> None:
        packet = self._packet_protocol.deserialize_packet(raw)
        if packet is None:
            return
        with self._peer_locks[username]:
            raw_envelope = self._decrypt_incoming(username, packet)
            if raw_envelope is None:
                return
        envelope = self._envelope_protocol.deserialize_envelope(raw_envelope)
        self._x3dh_protocol.confirm_session(username)
        for callback in list(self._incoming_envelope_callbacks):
            callback(username, envelope)

    def _decrypt_incoming(self, username: str, packet: MessagePacket) -> str | None:
        """Try to decrypt an incoming packet.  Must be called under peer lock.

        Strategy: "try existing ratchet first, fallback to X3DH re-init".
        This handles normal messages, unacked init repeats, and genuine
        session resets — all in one linear flow.
        """
        cipher = self._load_cipher(username)

        # Path 1: existing ratchet session → try decrypting with it
        if cipher is not None:
            try:
                result = cipher.decrypt(packet.sealed_message)
                self._persist_cipher(username, cipher)
                return result
            except RatchetDecryptError:
                if not isinstance(packet, MessageWithX3DHInitPacket):
                    return None

        # Path 2: no session OR existing session failed, AND packet carries X3DH init
        if not isinstance(packet, MessageWithX3DHInitPacket):
            return None

        cipher = self._init_ratchet_from_x3dh_init(username, packet)
        if cipher is None:
            return None
        try:
            result = cipher.decrypt(packet.sealed_message)
            self._persist_cipher(username, cipher)
            return result
        except RatchetDecryptError:
            logger.warning("Both ratchet paths failed for %s, message unrecoverable", username)
            return None

    # ── Send-side cipher management ─────────────────────────────────

    def _get_or_create_cipher_for_send(
        self, username: str, session: X3DHOutboundSession,
    ) -> DoubleRatchetCipher:
        cipher = self._load_cipher(username)
        if cipher is not None:
            return cipher
        # No ratchet state → initialize as initiator from X3DH
        if session.peer_spk_pub is None or session.peer_ik_pub is None:
            raise ValueError("Missing peer ratchet initialization metadata")
        ik_local = self._require_identity().dh_pub
        ik_remote = session.peer_ik_pub
        state = ratchet_init_alice(session.shared_key, session.peer_spk_pub)
        # SK consumed → delete from SessionKeyStore (Spec §8.1)
        self._session_key_store.delete_shared_key(self._logged_in_username, username)
        cipher = DoubleRatchetCipher(state, ik_local, ik_remote, is_initiator=True)
        self._ciphers[username] = cipher
        return cipher

    # ── Receive-side X3DH init handling ─────────────────────────────

    def _init_ratchet_from_x3dh_init(
        self, username: str, packet: MessageWithX3DHInitPacket,
    ) -> DoubleRatchetCipher | None:
        """Establish inbound X3DH session and initialize DR as responder."""
        try:
            inbound = self._x3dh_protocol.establish_inbound_session(username, packet)
        except Exception as exc:
            logger.warning("X3DH inbound session failed for %s: %s", username, exc)
            return None
        ik_local = self._require_identity().dh_pub
        ik_remote = base64.b64decode(packet.ik_pub_initiator)
        state = ratchet_init_bob(inbound.shared_key, inbound.spk_priv, inbound.spk_pub)
        # SK consumed → delete from SessionKeyStore (Spec §8.1)
        self._session_key_store.delete_shared_key(self._logged_in_username, username)
        cipher = DoubleRatchetCipher(state, ik_local, ik_remote, is_initiator=False)
        self._ciphers[username] = cipher
        return cipher

    # ── Cipher loading / persistence ────────────────────────────────

    def _load_cipher(self, username: str) -> DoubleRatchetCipher | None:
        cached = self._ciphers.get(username)
        if cached is not None:
            return cached
        info = self._ratchet_store.load(self._logged_in_username, username)
        if info is None:
            return None
        cipher = DoubleRatchetCipher(info.state, info.ik_local, info.ik_remote, info.is_initiator)
        self._ciphers[username] = cipher
        return cipher

    def _persist_cipher(self, username: str, cipher: DoubleRatchetCipher) -> None:
        self._ratchet_store.save(
            self._logged_in_username, username,
            cipher.state, cipher.ik_local, cipher.ik_remote, cipher.is_initiator,
        )
        self._ciphers[username] = cipher

    # ── Packet serialization (unchanged from before) ────────────────

    def _serialize_packet(self, session: X3DHOutboundSession, sealed_message: str) -> str:
        if session.init_packet_metadata is None:
            return self._packet_protocol.serialize_message_packet(
                MessagePacket(sealed_message=sealed_message),
            )
        return self._packet_protocol.serialize_x3dh_init_packet(
            MessageWithX3DHInitPacket(
                ik_pub_initiator=session.init_packet_metadata.ik_pub_initiator,
                ek_pub_initiator=session.init_packet_metadata.ek_pub_initiator,
                spk_id_responder=session.init_packet_metadata.spk_id_responder,
                opk_id_responder=session.init_packet_metadata.opk_id_responder,
                sealed_message=sealed_message,
            ),
        )

    # ── Helpers ─────────────────────────────────────────────────────

    def _require_identity(self):
        identity = self._identity_store.get(self._logged_in_username)
        if identity is None:
            raise ValueError(f"Missing identity keys for {self._logged_in_username}")
        return identity
