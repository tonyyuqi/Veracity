from __future__ import annotations

import base64
import os

from cryptography.hazmat.primitives.ciphers.aead import AESGCM


class AccessTokenCrypto:
    _NONCE_SIZE = 12
    _ENC_VERSION_PREFIX = "v1:"

    def __init__(self, master_key: bytes) -> None:
        if len(master_key) != 32:
            raise ValueError("Invalid AES-256 key length")
        self._aead = AESGCM(master_key)

    def encrypt_and_encode(self, plaintext: bytes) -> str:
        nonce = os.urandom(self._NONCE_SIZE)
        ciphertext = self._aead.encrypt(nonce, plaintext, associated_data=None)
        payload = nonce + ciphertext
        payload_b64 = base64.b64encode(payload).decode("ascii")
        return f"{self._ENC_VERSION_PREFIX}{payload_b64}"

    def decode_and_decrypt(self, stored_value: str) -> bytes:
        if not stored_value.startswith(self._ENC_VERSION_PREFIX):
            raise ValueError("Unsupported encrypted payload format for access token")

        payload_b64 = stored_value[len(self._ENC_VERSION_PREFIX) :]
        payload = base64.b64decode(payload_b64)
        if len(payload) <= self._NONCE_SIZE:
            raise ValueError("Corrupted encrypted payload for access token")
        nonce = payload[: self._NONCE_SIZE]
        ciphertext = payload[self._NONCE_SIZE :]
        return self._aead.decrypt(nonce, ciphertext, associated_data=None)

    @staticmethod
    def generate_master_key() -> bytes:
        return AESGCM.generate_key(bit_length=256)
