"""
Local device material lifecycle: registration, persistence, rotation, reset.

Orchestrates crypto (x3dh_keys), network (DevicesAPI), and store
(IdentityKeyStore, PreKeyStore) layers. Holds no crypto, HTTP, or DB logic.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import uuid4

from crypto.x3dh_keys import generate_ed25519_keypair, generate_x25519_keypair, sign_prekey_bundle
from network.devices_api import (
    DevicesAPI,
    RegisterBundleResult,
    ReplaceKeyResult,
    UploadPreKeysResult,
)
from storage.identity_key_store import IdentityKeyStore, IdentityKeys
from storage.prekey_store import PreKeyStore, RawKeyPair


class PrekeyService:
    _SPK_LIFETIME = timedelta(days=30)
    _DEFAULT_OPK_COUNT = 100

    def __init__(
        self,
        identity_store: IdentityKeyStore | None = None,
        prekey_store: PreKeyStore | None = None,
        devices_api: DevicesAPI | None = None,
    ) -> None:
        self._identity_store = identity_store or IdentityKeyStore()
        self._prekey_store = prekey_store or PreKeyStore()
        self._devices_api = devices_api or DevicesAPI()

    def has_local_prekey_bundle(self, username: str) -> bool:
        return self.get_local_device_registration(username) is not None

    def get_local_device_registration(self, username: str) -> IdentityKeys | None:
        identity = self._identity_store.get(username)
        if identity is None:
            return None
        if self._prekey_store.get_current_signed_prekey(username) is None:
            return None
        return identity

    def clear_local_device_registration(self, username: str) -> None:
        self._identity_store.delete(username)
        self._prekey_store.clear_all(username)

    def register_device(
        self, username: str, access_token: str, opk_count: int = _DEFAULT_OPK_COUNT,
    ) -> RegisterBundleResult:

        # [Crypto] generate keys
        signing_priv, signing_pub = generate_ed25519_keypair()
        dh_priv, dh_pub = generate_x25519_keypair()

        spk_id, spk_priv, spk_pub, spk_expires = _generate_spk(self._SPK_LIFETIME)
        opk_pairs = [_generate_opk() for _ in range(opk_count)]

        signature = sign_prekey_bundle(
            signing_private_key=signing_priv,
            username=username,
            identity_dh_pub=dh_pub,
            signed_prekey_id=spk_id,
            signed_prekey_pub=spk_pub,
            expires_at=spk_expires,
        )

        # [Network] register to server (irreversible)
        # Note: we must register to server first and store
        # later because network tends to be more unstable than
        # local storage. Otherwise, if network failed, we would 
        # have an orphanded key stored locally.
        result = self._devices_api.register_prekey_bundle(
            access_token, signing_pub, dh_pub,
            spk_id, spk_pub, spk_expires, signature,
            [(p.prekey_id, p.public_key) for p in opk_pairs],
        )
        if not result.is_success:
            return result

        # [Store] persist the keys locally
        # The stage intentionally does not handle errors
        # Errors at the storage layer is much less likely than
        # (and unexpected) at network layer. So fail-fast here.
        self._identity_store.save(username, IdentityKeys(
            device_id=result.device_id,
            signing_pub=signing_pub, signing_priv=signing_priv,
            dh_pub=dh_pub, dh_priv=dh_priv,
        ))
        self._prekey_store.save_signed_prekey(
            username, RawKeyPair(spk_id, spk_pub, spk_priv), spk_expires,
        )
        self._prekey_store.save_onetime_prekeys(username, opk_pairs)
        return result

    def rotate_signed_prekey(
        self, username: str, access_token: str,
    ) -> ReplaceKeyResult:
        # [Precondition] load existing identity keys
        # Rotation requires the signing private key (to sign the new
        # bundle) and the DH public key (included in the signed message).
        # Without them, the server will reject the signature.
        identity = self._identity_store.get(username)
        if identity is None:
            return ReplaceKeyResult(False, "No identity keys. Register device first.")

        # [Crypto] generate new signed prekey and sign the bundle
        spk_id, spk_priv, spk_pub, spk_expires = _generate_spk(self._SPK_LIFETIME)
        signature = sign_prekey_bundle(
            signing_private_key=identity.signing_priv,
            username=username,
            identity_dh_pub=identity.dh_pub,
            signed_prekey_id=spk_id,
            signed_prekey_pub=spk_pub,
            expires_at=spk_expires,
        )

        # [Network] push the new signed prekey to server
        result = self._devices_api.replace_signed_prekey(
            access_token, spk_id, spk_pub, spk_expires, signature,
        )
        if not result.is_success:
            return result

        # [Store] persist the new signed prekey locally
        # save_signed_prekey internally marks the old SPK as
        # non-current, so we don't need to do that explicitly.
        self._prekey_store.save_signed_prekey(
            username, RawKeyPair(spk_id, spk_pub, spk_priv), spk_expires,
        )
        return result

    def replenish_one_time_prekeys(
        self, username: str, access_token: str, count: int = _DEFAULT_OPK_COUNT,
    ) -> UploadPreKeysResult:
        # [Crypto] generate one-time prekeys
        # No signing needed. Server authenticates via device session.
        opk_pairs = [_generate_opk() for _ in range(count)]

        # [Network] upload public keys to server
        result = self._devices_api.upload_one_time_prekeys(
            access_token, [(p.prekey_id, p.public_key) for p in opk_pairs],
        )
        if not result.is_success:
            return result

        # [Store] persist private keys locally
        # Only public keys were sent to server; private keys stay
        # local for decrypting future X3DH initial messages.
        self._prekey_store.save_onetime_prekeys(username, opk_pairs)
        return result


def _generate_spk(lifetime: timedelta) -> tuple[str, bytes, bytes, datetime]:
    priv, pub = generate_x25519_keypair()
    return str(uuid4()), priv, pub, datetime.now(timezone.utc) + lifetime


def _generate_opk() -> RawKeyPair:
    priv, pub = generate_x25519_keypair()
    return RawKeyPair(str(uuid4()), pub, priv)
