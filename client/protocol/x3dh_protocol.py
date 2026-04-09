from __future__ import annotations

import base64
import json
import logging
from dataclasses import dataclass
from datetime import datetime

from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey

from crypto.secret_cipher import SecretCipher, SecretError
from crypto.x3dh_key_agreement import x3dh_initiate, x3dh_respond
from crypto.x3dh_keys import verify_prekey_bundle
from network.devices_api import DevicesAPI
from protocol.messaging_packet_protocol import MessageWithX3DHInitPacket
from storage.access_token_store import AccessTokenStore
from storage.database_types import DatabaseBase, UnackedX3DHInitRow
from storage.identity_key_store import IdentityKeyStore
from storage.peer_identity_store import PeerIdentityStore
from storage.prekey_store import PreKeyStore
from storage.secret_key_provider import KeyringKeyProvider
from storage.session_key_store import SessionKeyStore

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class X3DHOutboundSession:
    shared_key: bytes
    init_packet_metadata: MessageWithX3DHInitPacket | None = None
    peer_spk_pub: bytes | None = None  # responder's signed prekey pub (for DR init)
    peer_ik_pub: bytes | None = None   # responder's identity DH pub (for DR associated data)


@dataclass(frozen=True, slots=True)
class X3DHInboundResult:
    """Returned by establish_inbound_session for Double Ratchet initialization."""
    shared_key: bytes
    spk_priv: bytes   # responder's SPK private key (becomes initial ratchet priv)
    spk_pub: bytes    # responder's SPK public key  (becomes initial ratchet pub)


class X3DHProtocol:
    def __init__(
        self,
        logged_in_username: str,
        devices_api: DevicesAPI | None = None,
        identity_store: IdentityKeyStore | None = None,
        prekey_store: PreKeyStore | None = None,
        session_key_store: SessionKeyStore | None = None,
        access_token_store: AccessTokenStore | None = None,
        peer_identity_store: PeerIdentityStore | None = None,
    ) -> None:
        self._logged_in_username = logged_in_username
        self._devices_api = devices_api or DevicesAPI()
        self._identity_store = identity_store or IdentityKeyStore()
        self._prekey_store = prekey_store or PreKeyStore()
        self._session_key_store = session_key_store or SessionKeyStore()
        self._access_token_store = access_token_store or AccessTokenStore()
        self._peer_identity_store = peer_identity_store or PeerIdentityStore()
        self._db = self._session_key_store._db
        self._db.create_tables(DatabaseBase)
        self._cipher = SecretCipher.for_purpose("unacked-x3dh-init", KeyringKeyProvider().get_root_key())

    # ── public query API ────────────────────────────────────────────

    def get_shared_key(self, username: str) -> bytes | None:
        return self._session_key_store.get_shared_key(self._logged_in_username, username)

    def unacked_init_packet(self, username: str) -> MessageWithX3DHInitPacket | None:
        """The X3DH init packet to re-attach to every outbound message,
        or None once the peer has proven they hold the session key."""
        meta = self._load_unacked_init(username)
        if meta is None:
            return None
        return _meta_dict_to_packet(meta)

    # ── public mutation API ─────────────────────────────────────────

    def confirm_session(self, username: str) -> None:
        """Peer proved they hold the session key — stop re-sending init metadata."""
        self._delete_unacked_init(username)

    def ensure_outbound_session(self, username: str) -> X3DHOutboundSession:
        shared_key = self.get_shared_key(username)
        if shared_key is not None:
            meta = self._load_unacked_init(username)
            if meta is not None:
                outbound_session = _outbound_session_from_meta(shared_key, meta)
                if outbound_session is not None:
                    return outbound_session
                logger.warning(
                    "Recreating outbound session for %s->%s because stored init metadata is incomplete",
                    self._logged_in_username,
                    username,
                )
                self.reset_peer_session(username)
                return self._initiate_new_session(username)
            return X3DHOutboundSession(shared_key=shared_key)
        return self._initiate_new_session(username)

    def establish_inbound_session(self, username: str, packet: MessageWithX3DHInitPacket) -> X3DHInboundResult:
        identity = self._require_identity_keys()
        spk_priv = self._prekey_store.get_signed_prekey_private(
            self._logged_in_username, packet.spk_id_responder,
        )
        opk_priv = (
            self._prekey_store.consume_onetime_prekey(self._logged_in_username, packet.opk_id_responder)
            if packet.opk_id_responder
            else None
        )
        shared_key = x3dh_respond(
            ik_priv_responder=identity.dh_priv,
            spk_priv_responder=spk_priv,
            ik_pub_initiator=base64.b64decode(packet.ik_pub_initiator),
            ek_pub_initiator=base64.b64decode(packet.ek_pub_initiator),
            opk_priv_responder=opk_priv,
        )
        spk_pub = X25519PrivateKey.from_private_bytes(spk_priv).public_key().public_bytes_raw()
        self._session_key_store.save_shared_key(self._logged_in_username, username, shared_key)
        self._delete_unacked_init(username)
        return X3DHInboundResult(shared_key=shared_key, spk_priv=spk_priv, spk_pub=spk_pub)

    def reset_peer_session(self, username: str) -> None:
        self._session_key_store.delete_shared_key(self._logged_in_username, username)
        self._delete_unacked_init(username)

    # ── private: new session initiation ─────────────────────────────

    def _initiate_new_session(self, username: str) -> X3DHOutboundSession:
        access_token = self._require_access_token()
        identity = self._require_identity_keys()
        claim = self._devices_api.claim_prekey_bundle(access_token=access_token, target_username=username)
        bundle = claim.bundle
        if bundle is None:
            raise ValueError(f"Missing prekey bundle for {username}")

        expires_at = datetime.fromisoformat(bundle.signed_prekey_expires_at.replace("Z", "+00:00"))
        is_valid_bundle = verify_prekey_bundle(
            signing_public_key=bundle.identity_signing_key,
            signature=bundle.bundle_signature,
            username=bundle.username,
            identity_dh_pub=bundle.identity_dh_key,
            signed_prekey_id=bundle.signed_prekey_id,
            signed_prekey_pub=bundle.signed_prekey_pub,
            expires_at=expires_at,
        )
        if not is_valid_bundle:
            raise ValueError(f"Invalid prekey bundle signature for {username}")

        self._peer_identity_store.observe_peer_identity(
            self._logged_in_username,
            bundle.username,
            bundle.device_id,
            bundle.identity_signing_key,
            bundle.identity_dh_key,
        )

        init = x3dh_initiate(
            ik_priv_initiator=identity.dh_priv,
            ik_pub_responder=bundle.identity_dh_key,
            spk_pub_responder=bundle.signed_prekey_pub,
            opk_pub_responder=bundle.one_time_prekey_pub,
        )
        self._session_key_store.save_shared_key(self._logged_in_username, username, init.shared_key)

        # Persist init metadata so we can re-attach it to every outbound
        # message until the peer proves they hold the session key.
        meta = {
            "ik_pub": base64.b64encode(identity.dh_pub).decode("ascii"),
            "ek_pub": base64.b64encode(init.ephemeral_pub).decode("ascii"),
            "spk_id": bundle.signed_prekey_id,
            "opk_id": bundle.one_time_prekey_id,
            "peer_spk_pub": base64.b64encode(bundle.signed_prekey_pub).decode("ascii"),
            "peer_ik_pub": base64.b64encode(bundle.identity_dh_key).decode("ascii"),
        }
        self._save_unacked_init(username, meta)

        return X3DHOutboundSession(
            shared_key=init.shared_key,
            init_packet_metadata=_meta_dict_to_packet(meta),
            peer_spk_pub=bundle.signed_prekey_pub,
            peer_ik_pub=bundle.identity_dh_key,
        )

    # ── private: unacknowledged init persistence ───────────────────────────

    def _save_unacked_init(self, peer_username: str, meta: dict) -> None:
        context = self._unacked_init_context(peer_username)
        sealed = self._cipher.seal_text(json.dumps(meta), context=context)
        with self._db.session() as session:
            session.merge(UnackedX3DHInitRow(
                username=self._logged_in_username,
                peer_username=peer_username,
                init_metadata_sealed=sealed,
            ))

    def _load_unacked_init(self, peer_username: str) -> dict | None:
        with self._db.session() as session:
            row = session.get(UnackedX3DHInitRow, (self._logged_in_username, peer_username))
        if row is None:
            return None
        try:
            raw = self._cipher.open_text(row.init_metadata_sealed, context=self._unacked_init_context(peer_username))
            return json.loads(raw)
        except (SecretError, json.JSONDecodeError) as exc:
            logger.warning("Discarding unreadable unacknowledged init for %s->%s: %s", self._logged_in_username, peer_username, exc)
            self._delete_unacked_init(peer_username)
            return None

    def _delete_unacked_init(self, peer_username: str) -> None:
        with self._db.session() as session:
            row = session.get(UnackedX3DHInitRow, (self._logged_in_username, peer_username))
            if row is not None:
                session.delete(row)

    def _unacked_init_context(self, peer_username: str) -> bytes:
        return f"{self._logged_in_username}:{peer_username}:init".encode("utf-8")

    # ── private: helpers ────────────────────────────────────────────

    def _require_identity_keys(self):
        identity = self._identity_store.get(self._logged_in_username)
        if identity is None:
            raise ValueError(f"Missing identity keys for {self._logged_in_username}")
        return identity

    def _require_access_token(self) -> str:
        access_token = self._access_token_store.get_access_token(self._logged_in_username)
        if access_token is None:
            raise ValueError(f"Missing access token for {self._logged_in_username}")
        return access_token


def _meta_dict_to_packet(meta: dict) -> MessageWithX3DHInitPacket:
    return MessageWithX3DHInitPacket(
        sealed_message="",
        ik_pub_initiator=meta["ik_pub"],
        ek_pub_initiator=meta["ek_pub"],
        spk_id_responder=meta["spk_id"],
        opk_id_responder=meta.get("opk_id"),
    )


def _outbound_session_from_meta(shared_key: bytes, meta: dict) -> X3DHOutboundSession | None:
    peer_spk_pub = _decode_optional_b64(meta.get("peer_spk_pub"))
    peer_ik_pub = _decode_optional_b64(meta.get("peer_ik_pub"))
    if peer_spk_pub is None or peer_ik_pub is None:
        return None
    return X3DHOutboundSession(
        shared_key=shared_key,
        init_packet_metadata=_meta_dict_to_packet(meta),
        peer_spk_pub=peer_spk_pub,
        peer_ik_pub=peer_ik_pub,
    )


def _decode_optional_b64(value: object) -> bytes | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        return base64.b64decode(value)
    except Exception:
        return None
