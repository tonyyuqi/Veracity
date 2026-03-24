"""
Authenticated encryption for client secrets.

SecretCipher wraps AES-256-GCM-SIV with a versioned, self-contained sealed format.
Use `for_purpose()` to derive per-use encryption keys from a single root key.

Every seal/open call requires an explicit `context` (AAD) that binds the
ciphertext to its intended storage location, preventing ciphertext transplant.

Data flow::

                    ┌─────────────────────────────────────┐
                    │           SecretCipher              │
                    │                                     │
    seal_text ──►  UTF-8 encode ──► seal_bytes ──► "v2:…" │
                    │                                     │
    open_text ◄──  UTF-8 decode ◄── open_bytes ◄── "v2:…" │
                    │                                     │
                    └─────────────────────────────────────┘

When to use which:

- `seal_text` and `open_text`: string data: tokens, passwords, JSON.
- `seal_bytes` and `open_bytes`: binary data: key material, files.
"""

from __future__ import annotations

import base64
import binascii
import os

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCMSIV
from cryptography.hazmat.primitives.kdf.hkdf import HKDF


class SecretError(Exception):
    pass


class SecretFormatError(SecretError):
    pass


class SecretDecryptError(SecretError):
    pass


class SecretCipher:
    """AES-256-GCM-SIV cipher with HKDF key derivation per purpose.

    Usage::

        from crypto.secret_cipher import SecretCipher
        from storage.secret_key_provider import KeyringKeyProvider

        cipher = SecretCipher.for_purpose("access-token", KeyringKeyProvider().get_root_key())
        sealed = cipher.seal_text("my-secret-token", context=b"alice")
        plaintext = cipher.open_text(sealed, context=b"alice")   # "my-secret-token"
    """

    _NONCE_SIZE = 12
    _VERSION_PREFIX = "v2:"
    _HKDF_INFO_PREFIX = b"veracity-secret:"

    def __init__(self, key: bytes) -> None:
        if len(key) != 32:
            raise ValueError("SecretCipher requires a 32-byte key")
        self._aead = AESGCMSIV(key)

    @classmethod
    def for_purpose(cls, purpose: str, root_key: bytes) -> SecretCipher:
        purpose = purpose.strip()
        if not purpose:
            raise ValueError("purpose cannot be empty")
        purpose_key = HKDF(
            algorithm=hashes.SHA256(), length=32, salt=None,
            info=cls._HKDF_INFO_PREFIX + purpose.encode("utf-8"),
        ).derive(root_key)
        return cls(purpose_key)

    def seal_text(self, plaintext: str, *, context: bytes) -> str:
        return self.seal_bytes(plaintext.encode("utf-8"), context=context)

    def seal_bytes(self, plaintext: bytes, *, context: bytes) -> str:
        nonce = os.urandom(self._NONCE_SIZE)
        ciphertext = self._aead.encrypt(nonce, plaintext, associated_data=context)
        return self._VERSION_PREFIX + self._encode_payload(nonce + ciphertext)

    def open_text(self, sealed: str, *, context: bytes) -> str:
        return self.open_bytes(sealed, context=context).decode("utf-8")

    def open_bytes(self, sealed: str, *, context: bytes) -> bytes:
        payload = self._decode_payload(sealed)
        if len(payload) <= self._NONCE_SIZE:
            raise SecretFormatError("Corrupted secret payload")

        nonce = payload[: self._NONCE_SIZE]
        ciphertext = payload[self._NONCE_SIZE :]
        try:
            return self._aead.decrypt(nonce, ciphertext, associated_data=context)
        except InvalidTag as exc:
            raise SecretDecryptError("Unable to decrypt secret payload") from exc

    def _decode_payload(self, sealed: str) -> bytes:
        if not sealed.startswith(self._VERSION_PREFIX):
            raise SecretFormatError("Unsupported secret payload format")

        encoded_payload = sealed[len(self._VERSION_PREFIX) :]
        try:
            return base64.b64decode(encoded_payload, validate=True)
        except binascii.Error as exc:
            raise SecretFormatError("Secret payload is not valid base64") from exc

    @staticmethod
    def _encode_payload(payload: bytes) -> str:
        return base64.b64encode(payload).decode("ascii")
