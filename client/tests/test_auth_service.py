import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock

CLIENT_ROOT = Path(__file__).resolve().parents[1]
if str(CLIENT_ROOT) not in sys.path:
    sys.path.insert(0, str(CLIENT_ROOT))

from services.auth_service import AuthService


class EnsureActiveDeviceSessionTests(unittest.TestCase):
    def test_rejects_when_no_active_session(self) -> None:
        service, _api, _tokens, _device_sessions = _make_service()

        is_success, message = service.ensure_active_device_session()

        self.assertFalse(is_success)
        self.assertEqual(message, "No active session.")

    def test_delegates_to_device_session_service(self) -> None:
        service, _api, _tokens, device_sessions = _make_service()
        service._logged_in_username = "alice"
        service._access_token = "token"
        device_sessions.ensure_active_device_session.return_value = (True, "Active device session restored.")

        is_success, message = service.ensure_active_device_session()

        self.assertTrue(is_success)
        self.assertIn("restored", message)
        device_sessions.ensure_active_device_session.assert_called_once_with("alice", "token")


def _make_service() -> tuple[AuthService, MagicMock, MagicMock, MagicMock]:
    api = MagicMock()
    token_store = MagicMock()
    prekey_service = MagicMock()
    device_session_service = MagicMock()
    return (
        AuthService(
            api_client=api,
            token_store=token_store,
            prekey_service=prekey_service,
            device_session_service=device_session_service,
        ),
        api,
        token_store,
        device_session_service,
    )


if __name__ == "__main__":
    unittest.main()
