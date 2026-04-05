from __future__ import annotations

import base64
from dataclasses import dataclass
from datetime import datetime

from crypto.x3dh_key_agreement import x3dh_initiate, x3dh_respond
from crypto.x3dh_keys import verify_prekey_bundle
from network.devices_api import DevicesAPI
from protocol.messaging_packet_protocol import MessageWithX3DHInitPacket
from storage.access_token_store import AccessTokenStore
from storage.identity_key_store import IdentityKeyStore
from storage.prekey_store import PreKeyStore
from storage.session_key_store import SessionKeyStore


@dataclass(frozen=True, slots=True)
class X3DHOutboundSession:
    shared_key: bytes
    init_packet_metadata: MessageWithX3DHInitPacket | None = None


class X3DHProtocol:
    def __init__(
        self,
        logged_in_username: str,
        devices_api: DevicesAPI | None = None,
        identity_store: IdentityKeyStore | None = None,
        prekey_store: PreKeyStore | None = None,
        session_key_store: SessionKeyStore | None = None,
        access_token_store: AccessTokenStore | None = None,
    ) -> None:
        self._logged_in_username = logged_in_username
        self._devices_api = devices_api or DevicesAPI()
        self._identity_store = identity_store or IdentityKeyStore()
        self._prekey_store = prekey_store or PreKeyStore()
        self._session_key_store = session_key_store or SessionKeyStore()
        self._access_token_store = access_token_store or AccessTokenStore()

    def get_shared_key(self, username: str) -> bytes | None:
        return self._session_key_store.get_shared_key(self._logged_in_username, username)

    def ensure_outbound_session(self, username: str) -> X3DHOutboundSession:
        shared_key = self.get_shared_key(username)
        if shared_key is not None:
            return X3DHOutboundSession(shared_key=shared_key)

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
        init = x3dh_initiate(
            ik_priv_initiator=identity.dh_priv,
            ik_pub_responder=bundle.identity_dh_key,
            spk_pub_responder=bundle.signed_prekey_pub,
            opk_pub_responder=bundle.one_time_prekey_pub,
        )
        self._session_key_store.save_shared_key(self._logged_in_username, username, init.shared_key)
        return X3DHOutboundSession(
            shared_key=init.shared_key,
            init_packet_metadata=MessageWithX3DHInitPacket(
                sealed_message="",
                ik_pub_initiator=base64.b64encode(identity.dh_pub).decode("ascii"),
                ek_pub_initiator=base64.b64encode(init.ephemeral_pub).decode("ascii"),
                spk_id_responder=bundle.signed_prekey_id,
                opk_id_responder=bundle.one_time_prekey_id,
            ),
        )

    def establish_inbound_session(self, username: str, packet: MessageWithX3DHInitPacket) -> bytes:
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
        self._session_key_store.save_shared_key(self._logged_in_username, username, shared_key)
        return shared_key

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
