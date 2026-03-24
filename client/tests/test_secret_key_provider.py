import sys
import unittest
from pathlib import Path
from unittest import mock

CLIENT_ROOT = Path(__file__).resolve().parents[1]
if str(CLIENT_ROOT) not in sys.path:
    sys.path.insert(0, str(CLIENT_ROOT))

from storage.secret_key_provider import KeyringKeyProvider


class FakeBackend:
    def __init__(self, priority: float) -> None:
        self.priority = priority


class FakeKeyringModule:
    def __init__(self, priority: float = 5, stored_value: str | None = None) -> None:
        self._backend = FakeBackend(priority)
        self._stored_value = stored_value

    def get_keyring(self) -> FakeBackend:
        return self._backend

    def get_password(self, _service: str, _entry: str) -> str | None:
        return self._stored_value

    def set_password(self, _service: str, _entry: str, value: str) -> None:
        self._stored_value = value


class KeyringKeyProviderTests(unittest.TestCase):
    def test_generates_and_reuses_root_key(self) -> None:
        provider = KeyringKeyProvider(keyring_module=FakeKeyringModule())

        first_key = provider.get_root_key()
        second_key = provider.get_root_key()

        self.assertEqual(first_key, second_key)
        self.assertEqual(len(first_key), 32)

    def test_rejects_invalid_stored_value(self) -> None:
        provider = KeyringKeyProvider(keyring_module=FakeKeyringModule(stored_value="not-base64"))

        with self.assertRaises(Exception):
            provider.get_root_key()

    def test_rejects_unavailable_backend(self) -> None:
        fake_default = FakeKeyringModule(priority=0)
        with mock.patch("storage.secret_key_provider._default_keyring", fake_default), \
             mock.patch("storage.secret_key_provider._keyring_core"):
            with self.assertRaises(RuntimeError):
                KeyringKeyProvider()

    def test_rejects_insecure_backend(self) -> None:
        """PlaintextKeyring has priority 0.5 — available but not OS-native."""
        fake_default = FakeKeyringModule(priority=0.5)
        with mock.patch("storage.secret_key_provider._default_keyring", fake_default), \
             mock.patch("storage.secret_key_provider._keyring_core"):
            with self.assertRaises(RuntimeError):
                KeyringKeyProvider()

    def test_rejects_wrong_length_key(self) -> None:
        import base64
        short_key = base64.b64encode(b"\x00" * 16).decode("ascii")
        provider = KeyringKeyProvider(keyring_module=FakeKeyringModule(stored_value=short_key))

        with self.assertRaises(ValueError):
            provider.get_root_key()


if __name__ == "__main__":
    unittest.main()
