import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock

CLIENT_ROOT = Path(__file__).resolve().parents[1]
if str(CLIENT_ROOT) not in sys.path:
    sys.path.insert(0, str(CLIENT_ROOT))

from network.auth_api import SessionAPIResult
from network.devices_api import RegisterBundleResult
from services.device_session_service import DeviceSessionService
from storage.identity_key_store import IdentityKeys


_LOCAL_IDENTITY = IdentityKeys(
    device_id="dev-123",
    signing_pub=b"\x01" * 32,
    signing_priv=b"\x02" * 32,
    dh_pub=b"\x03" * 32,
    dh_priv=b"\x04" * 32,
)


class EnsureActiveDeviceSessionTests(unittest.TestCase):
    def test_returns_success_when_session_already_bound(self) -> None:
        service, auth_api, prekeys, session_keys, ratchets = _make_service()
        auth_api.request_session_from_server.return_value = _session_result(device_id="dev-123")

        is_success, message = service.ensure_active_device_session("alice", "token")

        self.assertTrue(is_success)
        self.assertIn("ready", message.lower())
        prekeys.get_local_device_registration.assert_not_called()
        auth_api.request_bind_session_device.assert_not_called()
        prekeys.register_device.assert_not_called()
        session_keys.clear_all_for_user.assert_not_called()
        ratchets.clear_all_for_user.assert_not_called()

    def test_rebinds_existing_local_device_when_session_unbound(self) -> None:
        service, auth_api, prekeys, _session_keys, _ratchets = _make_service()
        auth_api.request_session_from_server.return_value = _session_result(device_id=None)
        prekeys.get_local_device_registration.return_value = _LOCAL_IDENTITY
        auth_api.request_bind_session_device.return_value = _session_result(device_id="dev-123")

        is_success, message = service.ensure_active_device_session("alice", "token")

        self.assertTrue(is_success)
        self.assertIn("restored", message.lower())
        bind_call = auth_api.request_bind_session_device.call_args.kwargs
        self.assertEqual(bind_call["access_token"], "token")
        self.assertEqual(bind_call["device_id"], "dev-123")
        self.assertIsInstance(bind_call["bind_signature"], str)
        self.assertTrue(bind_call["bind_signature"])
        prekeys.register_device.assert_not_called()

    def test_registers_new_device_when_no_local_registration_exists(self) -> None:
        service, auth_api, prekeys, _session_keys, _ratchets = _make_service()
        auth_api.request_session_from_server.return_value = _session_result(device_id=None)
        prekeys.get_local_device_registration.return_value = None
        prekeys.register_device.return_value = RegisterBundleResult(True, "Device registered.", "new-dev")

        is_success, message = service.ensure_active_device_session("alice", "token")

        self.assertTrue(is_success)
        self.assertIn("established", message.lower())
        auth_api.request_bind_session_device.assert_not_called()
        prekeys.register_device.assert_called_once_with("alice", "token")

    def test_bind_failure_clears_local_state_then_registers_new_device(self) -> None:
        service, auth_api, prekeys, session_keys, ratchets = _make_service()
        auth_api.request_session_from_server.return_value = _session_result(device_id=None)
        prekeys.get_local_device_registration.return_value = _LOCAL_IDENTITY
        auth_api.request_bind_session_device.return_value = SessionAPIResult(False, "Active device not found.", status_code=404)
        prekeys.register_device.return_value = RegisterBundleResult(True, "Device registered.", "new-dev")

        is_success, message = service.ensure_active_device_session("alice", "token")

        self.assertTrue(is_success)
        self.assertIn("established", message.lower())
        prekeys.clear_local_device_registration.assert_called_once_with("alice")
        session_keys.clear_all_for_user.assert_called_once_with("alice")
        ratchets.clear_all_for_user.assert_called_once_with("alice")
        prekeys.register_device.assert_called_once_with("alice", "token")

    def test_returns_error_when_session_response_is_missing_session_id(self) -> None:
        service, auth_api, prekeys, _session_keys, _ratchets = _make_service()
        auth_api.request_session_from_server.return_value = SessionAPIResult(
            True,
            "Session is valid.",
            data={"user_id": "u1", "username": "alice", "device_id": None},
            status_code=200,
        )

        is_success, message = service.ensure_active_device_session("alice", "token")

        self.assertFalse(is_success)
        self.assertIn("session_id missing", message)
        prekeys.register_device.assert_not_called()

    def test_returns_registration_failure_after_bind_failure_cleanup(self) -> None:
        service, auth_api, prekeys, session_keys, ratchets = _make_service()
        auth_api.request_session_from_server.return_value = _session_result(device_id=None)
        prekeys.get_local_device_registration.return_value = _LOCAL_IDENTITY
        auth_api.request_bind_session_device.return_value = SessionAPIResult(False, "Invalid device bind signature", status_code=422)
        prekeys.register_device.return_value = RegisterBundleResult(False, "Unauthorized.")

        is_success, message = service.ensure_active_device_session("alice", "token")

        self.assertFalse(is_success)
        self.assertIn("failed to establish", message.lower())
        prekeys.clear_local_device_registration.assert_called_once_with("alice")
        session_keys.clear_all_for_user.assert_called_once_with("alice")
        ratchets.clear_all_for_user.assert_called_once_with("alice")


def _make_service() -> tuple[DeviceSessionService, MagicMock, MagicMock, MagicMock, MagicMock]:
    auth_api = MagicMock()
    prekey_service = MagicMock()
    session_key_store = MagicMock()
    ratchet_store = MagicMock()
    return (
        DeviceSessionService(
            auth_api=auth_api,
            prekey_service=prekey_service,
            session_key_store=session_key_store,
            ratchet_state_store=ratchet_store,
        ),
        auth_api,
        prekey_service,
        session_key_store,
        ratchet_store,
    )


def _session_result(device_id: str | None) -> SessionAPIResult:
    return SessionAPIResult(
        True,
        "Session is valid.",
        data={
            "user_id": "u1",
            "username": "alice",
            "session_id": "sess-1",
            "device_id": device_id,
        },
        status_code=200,
    )


if __name__ == "__main__":
    unittest.main()
