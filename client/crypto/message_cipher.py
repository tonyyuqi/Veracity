"""
Message encryption using a shared symmetric key (AES-256-GCM-SIV).

This module provides an interface for encrypting chat messages with 
the X3DH shared key. The interface is intentionally narrow so it can 
be swapped for a Double Ratchet implementation later without changing 
the upper layer code.
"""

from __future__ import annotations

from crypto.secret_cipher import SecretCipher, SecretDecryptError, SecretFormatError


class MessageEncryptError(Exception):
    pass


class MessageDecryptError(Exception):
    pass


class MessageCipher:
    """
    Encrypt / decrypt chat messages with a static shared key.

    Each message gets a fresh random nonce internally (via SecretCipher).
    The context (AAD) binds ciphertext to a conversation so it cannot
    be transplanted between different chat sessions.

    When Double Ratchet is ready, replace this class with one that
    ratchets the key per message. The public API (encrypt / decrypt)
    remains the same.
    """

    def __init__(self, shared_key: bytes, *, conversation_id: str) -> None:
        if len(shared_key) != 32:
            raise ValueError("shared_key must be 32 bytes")
        if not conversation_id:
            raise ValueError("conversation_id must not be empty")
        self._cipher = SecretCipher(shared_key)
        self._context = f"msg:{conversation_id}".encode("utf-8")

    def encrypt(self, plaintext: str) -> str:
        """
        Encrypt a message string. Returns an opaque sealed token.
        We use the term 'sealed' instead of 'ciphertext' because this value
        is a self-contained payload (version prefix + base64-encoded bytes)
        that includes nonce, ciphertext, and authentication tag.
        """
        try:
            return self._cipher.seal_text(plaintext, context=self._context)
        except Exception as exc:
            raise MessageEncryptError("Failed to encrypt message") from exc

    def decrypt(self, sealed: str) -> str:
        """Decrypt a sealed token back to the original message string."""
        try:
            return self._cipher.open_text(sealed, context=self._context)
        except (SecretDecryptError, SecretFormatError) as exc:
            raise MessageDecryptError("Failed to decrypt message") from exc
