import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock

CLIENT_ROOT = Path(__file__).resolve().parents[1]
if str(CLIENT_ROOT) not in sys.path:
    sys.path.insert(0, str(CLIENT_ROOT))

from network.devices_api import RegisterBundleResult
from services.auth_service import AuthService


class EnsureDevicePrekeyBundleRegisteredTests(unittest.TestCase):
    def test_rejects_when_no_active_session(self) -> None:
        service, _api, _tokens, _prekeys = _make_service()

        is_success, message = service.ensure_device_prekey_bundle_registered()

        self.assertFalse(is_success)
        self.assertEqual(message, "No active session.")

    def test_returns_success_when_local_bundle_exists(self) -> None:
        service, _api, _tokens, prekeys = _make_service()
        service._logged_in_username = "alice"
        service._access_token = "token"
        prekeys.has_local_prekey_bundle.return_value = True

        is_success, message = service.ensure_device_prekey_bundle_registered()

        self.assertTrue(is_success)
        self.assertIn("already registered", message)
        prekeys.register_device.assert_not_called()

    def test_registers_when_local_bundle_missing(self) -> None:
        service, _api, _tokens, prekeys = _make_service()
        service._logged_in_username = "alice"
        service._access_token = "token"
        prekeys.has_local_prekey_bundle.return_value = False
        prekeys.register_device.return_value = RegisterBundleResult(True, "Device registered.", "dev-1")

        is_success, message = service.ensure_device_prekey_bundle_registered()

        self.assertTrue(is_success)
        self.assertIn("registered", message)
        prekeys.register_device.assert_called_once_with("alice", "token")

    def test_returns_error_when_registration_fails(self) -> None:
        service, _api, _tokens, prekeys = _make_service()
        service._logged_in_username = "alice"
        service._access_token = "token"
        prekeys.has_local_prekey_bundle.return_value = False
        prekeys.register_device.return_value = RegisterBundleResult(False, "Unauthorized.")

        is_success, message = service.ensure_device_prekey_bundle_registered()

        self.assertFalse(is_success)
        self.assertIn("Failed to register device prekey bundle", message)


def _make_service() -> tuple[AuthService, MagicMock, MagicMock, MagicMock]:
    api = MagicMock()
    token_store = MagicMock()
    prekey_service = MagicMock()
    return (
        AuthService(api_client=api, token_store=token_store, prekey_service=prekey_service),
        api,
        token_store,
        prekey_service,
    )


if __name__ == "__main__":
    unittest.main()
