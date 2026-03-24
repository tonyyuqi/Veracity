import sys
import unittest
from pathlib import Path

CLIENT_ROOT = Path(__file__).resolve().parents[1]
if str(CLIENT_ROOT) not in sys.path:
    sys.path.insert(0, str(CLIENT_ROOT))

from crypto.secret_cipher import SecretCipher, SecretDecryptError, SecretError, SecretFormatError


class SecretCipherTests(unittest.TestCase):
    def setUp(self) -> None:
        self.cipher = SecretCipher(b"\x01" * 32)

    def test_seal_and_open_bytes_round_trip(self) -> None:
        sealed = self.cipher.seal_bytes(b"hello", context=b"test")

        self.assertEqual(self.cipher.open_bytes(sealed, context=b"test"), b"hello")

    def test_seal_and_open_text_round_trip(self) -> None:
        sealed = self.cipher.seal_text("token-value", context=b"test")

        self.assertEqual(self.cipher.open_text(sealed, context=b"test"), "token-value")

    def test_open_rejects_unknown_prefix(self) -> None:
        with self.assertRaises(SecretFormatError):
            self.cipher.open_bytes("v3:abcd", context=b"test")

    def test_open_rejects_invalid_base64(self) -> None:
        with self.assertRaises(SecretFormatError):
            self.cipher.open_bytes("v2:not-base64!!!", context=b"test")

    def test_open_rejects_truncated_payload(self) -> None:
        with self.assertRaises(SecretFormatError):
            self.cipher.open_bytes("v2:AA==", context=b"test")

    def test_open_rejects_wrong_key(self) -> None:
        sealed = self.cipher.seal_text("secret", context=b"test")
        other_cipher = SecretCipher(b"\x02" * 32)

        with self.assertRaises(SecretDecryptError):
            other_cipher.open_text(sealed, context=b"test")

    def test_context_mismatch_rejected(self) -> None:
        sealed = self.cipher.seal_text("secret", context=b"alice")

        with self.assertRaises(SecretDecryptError):
            self.cipher.open_text(sealed, context=b"bob")

    def test_empty_context_round_trip(self) -> None:
        sealed = self.cipher.seal_text("value", context=b"")

        self.assertEqual(self.cipher.open_text(sealed, context=b""), "value")


class SecretCipherPurposeTests(unittest.TestCase):
    def test_same_purpose_round_trip(self) -> None:
        cipher = SecretCipher.for_purpose("access-token", b"\x03" * 32)

        sealed = cipher.seal_text("value", context=b"ctx")

        self.assertEqual(cipher.open_text(sealed, context=b"ctx"), "value")

    def test_different_purpose_cannot_open(self) -> None:
        root_key = b"\x04" * 32
        token_cipher = SecretCipher.for_purpose("access-token", root_key)
        prekey_cipher = SecretCipher.for_purpose("signed-prekey", root_key)

        sealed = token_cipher.seal_text("value", context=b"ctx")

        with self.assertRaises(SecretDecryptError):
            prekey_cipher.open_text(sealed, context=b"ctx")

    def test_empty_purpose_rejected(self) -> None:
        with self.assertRaises(ValueError):
            SecretCipher.for_purpose("  ", b"\x05" * 32)


if __name__ == "__main__":
    unittest.main()
