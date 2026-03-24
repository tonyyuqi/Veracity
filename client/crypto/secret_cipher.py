"""
Authenticated encryption for client secrets.

SecretCipher wraps AES-256-GCM with a versioned, self-contained sealed format.
Use `for_purpose()` to derive per-use encryption keys from a single root key.

Data flow::

                    ┌─────────────────────────────────────┐
                    │           SecretCipher              │
                    │                                     │
    seal_text ──►  UTF-8 encode ──► seal_bytes ──► "v1:…" │
                    │                                     │
    open_text ◄──  UTF-8 decode ◄── open_bytes ◄── "v1:…" │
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
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF


class SecretError(Exception):
    pass


class SecretFormatError(SecretError):
    pass


class SecretDecryptError(SecretError):
    pass


class SecretCipher:
    """AES-256-GCM cipher with optional HKDF key derivation per purpose.

    Usage::

        from crypto.secret_cipher import SecretCipher
        from storage.secret_key_provider import KeyringKeyProvider

        cipher = SecretCipher.for_purpose("access-token", KeyringKeyProvider().get_root_key())
        sealed = cipher.seal_text("my-secret-token")
        plaintext = cipher.open_text(sealed)   # "my-secret-token"
    """

    _NONCE_SIZE = 12
    _VERSION_PREFIX = "v1:"
    _HKDF_INFO_PREFIX = b"veracity-secret:"

    def __init__(self, key: bytes) -> None:
        if len(key) != 32:
            raise ValueError("SecretCipher requires a 32-byte key")
        self._aead = AESGCM(key)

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

    def seal_text(self, plaintext: str) -> str:
        plaintext_bytes = plaintext.encode("utf-8")
        return self.seal_bytes(plaintext_bytes)

    def seal_bytes(self, plaintext: bytes) -> str:
        nonce = os.urandom(self._NONCE_SIZE)
        ciphertext = self._aead.encrypt(nonce, plaintext, associated_data=None)
        return self._VERSION_PREFIX + self._encode_payload(nonce + ciphertext)

    def open_text(self, sealed: str) -> str:
        plaintext_bytes = self.open_bytes(sealed)
        return plaintext_bytes.decode("utf-8")

    def open_bytes(self, sealed: str) -> bytes:
        payload = self._decode_payload(sealed)
        if len(payload) <= self._NONCE_SIZE:
            raise SecretFormatError("Corrupted secret payload")

        nonce = payload[: self._NONCE_SIZE]
        ciphertext = payload[self._NONCE_SIZE :]
        try:
            return self._aead.decrypt(nonce, ciphertext, associated_data=None)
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
