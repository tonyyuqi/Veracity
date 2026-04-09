import sys
import unittest
from unittest.mock import MagicMock, patch

CLIENT_ROOT = __import__("pathlib").Path(__file__).resolve().parents[1]
if str(CLIENT_ROOT) not in sys.path:
    sys.path.insert(0, str(CLIENT_ROOT))

from network.devices_api import RegisterBundleResult, ReplaceKeyResult, UploadPreKeysResult
from services.prekey_service import PrekeyService
from storage.identity_key_store import IdentityKeys


def _make_service(
    identity_store: MagicMock | None = None,
    prekey_store: MagicMock | None = None,
    devices_api: MagicMock | None = None,
) -> tuple[PrekeyService, MagicMock, MagicMock, MagicMock]:
    ids = identity_store or MagicMock()
    pks = prekey_store or MagicMock()
    api = devices_api or MagicMock()
    return PrekeyService(identity_store=ids, prekey_store=pks, devices_api=api), ids, pks, api


_IDENTITY = IdentityKeys(
    device_id="dev-123",
    signing_pub=b"\x01" * 32,
    signing_priv=b"\x02" * 32,
    dh_pub=b"\x03" * 32,
    dh_priv=b"\x04" * 32,
)


class RegisterDeviceTests(unittest.TestCase):
    @patch("services.prekey_service.sign_prekey_bundle", return_value=b"\x00" * 64)
    @patch("services.prekey_service.generate_x25519_keypair", return_value=(b"\xaa" * 32, b"\xbb" * 32))
    @patch("services.prekey_service.generate_ed25519_keypair", return_value=(b"\xcc" * 32, b"\xdd" * 32))
    def test_success_stores_all_keys(self, mock_ed, mock_x, mock_sign) -> None:
        svc, ids, pks, api = _make_service()
        api.register_prekey_bundle.return_value = RegisterBundleResult(True, "OK", "dev-42")

        result = svc.register_device("alice", "tok", opk_count=3)

        self.assertTrue(result.is_success)
        self.assertEqual(result.device_id, "dev-42")
        ids.save.assert_called_once()
        pks.save_signed_prekey.assert_called_once()
        pks.save_onetime_prekeys.assert_called_once()
        # Verify OPK count passed through
        opk_arg = pks.save_onetime_prekeys.call_args[0][1]
        self.assertEqual(len(opk_arg), 3)

    @patch("services.prekey_service.sign_prekey_bundle", return_value=b"\x00" * 64)
    @patch("services.prekey_service.generate_x25519_keypair", return_value=(b"\xaa" * 32, b"\xbb" * 32))
    @patch("services.prekey_service.generate_ed25519_keypair", return_value=(b"\xcc" * 32, b"\xdd" * 32))
    def test_network_failure_skips_store(self, mock_ed, mock_x, mock_sign) -> None:
        svc, ids, pks, api = _make_service()
        api.register_prekey_bundle.return_value = RegisterBundleResult(False, "Unauthorized.")

        result = svc.register_device("alice", "tok")

        self.assertFalse(result.is_success)
        ids.save.assert_not_called()
        pks.save_signed_prekey.assert_not_called()
        pks.save_onetime_prekeys.assert_not_called()

    @patch("services.prekey_service.sign_prekey_bundle", return_value=b"\x00" * 64)
    @patch("services.prekey_service.generate_x25519_keypair", return_value=(b"\xaa" * 32, b"\xbb" * 32))
    @patch("services.prekey_service.generate_ed25519_keypair", return_value=(b"\xcc" * 32, b"\xdd" * 32))
    def test_signature_uses_correct_keys(self, mock_ed, mock_x, mock_sign) -> None:
        svc, ids, pks, api = _make_service()
        api.register_prekey_bundle.return_value = RegisterBundleResult(True, "OK", "d")

        svc.register_device("bob", "tok", opk_count=1)

        sign_kwargs = mock_sign.call_args.kwargs
        self.assertEqual(sign_kwargs["signing_private_key"], b"\xcc" * 32)
        self.assertEqual(sign_kwargs["username"], "bob")
        self.assertEqual(sign_kwargs["identity_dh_pub"], b"\xbb" * 32)


class HasLocalPrekeyBundleTests(unittest.TestCase):
    def test_returns_local_identity_when_identity_and_current_spk_exist(self) -> None:
        svc, ids, pks, _api = _make_service()
        ids.get.return_value = _IDENTITY
        pks.get_current_signed_prekey.return_value = object()

        self.assertEqual(svc.get_local_device_registration("alice"), _IDENTITY)

    def test_returns_none_when_identity_missing(self) -> None:
        svc, ids, pks, _api = _make_service()
        ids.get.return_value = None

        self.assertIsNone(svc.get_local_device_registration("alice"))
        pks.get_current_signed_prekey.assert_not_called()

    def test_returns_none_when_current_spk_missing(self) -> None:
        svc, ids, pks, _api = _make_service()
        ids.get.return_value = _IDENTITY
        pks.get_current_signed_prekey.return_value = None

        self.assertIsNone(svc.get_local_device_registration("alice"))

    def test_returns_true_when_identity_and_current_spk_exist(self) -> None:
        svc, ids, pks, _api = _make_service()
        ids.get.return_value = _IDENTITY
        pks.get_current_signed_prekey.return_value = object()

        self.assertTrue(svc.has_local_prekey_bundle("alice"))

    def test_returns_false_when_identity_missing(self) -> None:
        svc, ids, pks, _api = _make_service()
        ids.get.return_value = None

        self.assertFalse(svc.has_local_prekey_bundle("alice"))
        pks.get_current_signed_prekey.assert_not_called()

    def test_returns_false_when_current_spk_missing(self) -> None:
        svc, ids, pks, _api = _make_service()
        ids.get.return_value = _IDENTITY
        pks.get_current_signed_prekey.return_value = None

        self.assertFalse(svc.has_local_prekey_bundle("alice"))

    def test_clear_local_device_registration_removes_identity_and_prekeys(self) -> None:
        svc, ids, pks, _api = _make_service()

        svc.clear_local_device_registration("alice")

        ids.delete.assert_called_once_with("alice")
        pks.clear_all.assert_called_once_with("alice")


class RotateSignedPreKeyTests(unittest.TestCase):
    @patch("services.prekey_service.sign_prekey_bundle", return_value=b"\x00" * 64)
    @patch("services.prekey_service.generate_x25519_keypair", return_value=(b"\xaa" * 32, b"\xbb" * 32))
    def test_success(self, mock_x, mock_sign) -> None:
        svc, ids, pks, api = _make_service()
        ids.get.return_value = _IDENTITY
        api.replace_signed_prekey.return_value = ReplaceKeyResult(True, "OK")

        result = svc.rotate_signed_prekey("alice", "tok")

        self.assertTrue(result.is_success)
        pks.save_signed_prekey.assert_called_once()
        # Verify signature uses stored identity keys
        sign_kwargs = mock_sign.call_args.kwargs
        self.assertEqual(sign_kwargs["signing_private_key"], _IDENTITY.signing_priv)
        self.assertEqual(sign_kwargs["identity_dh_pub"], _IDENTITY.dh_pub)

    def test_no_identity_returns_error(self) -> None:
        svc, ids, pks, api = _make_service()
        ids.get.return_value = None

        result = svc.rotate_signed_prekey("alice", "tok")

        self.assertFalse(result.is_success)
        self.assertIn("Register device first", result.message)
        api.replace_signed_prekey.assert_not_called()

    @patch("services.prekey_service.sign_prekey_bundle", return_value=b"\x00" * 64)
    @patch("services.prekey_service.generate_x25519_keypair", return_value=(b"\xaa" * 32, b"\xbb" * 32))
    def test_network_failure_skips_store(self, mock_x, mock_sign) -> None:
        svc, ids, pks, api = _make_service()
        ids.get.return_value = _IDENTITY
        api.replace_signed_prekey.return_value = ReplaceKeyResult(False, "Conflict")

        result = svc.rotate_signed_prekey("alice", "tok")

        self.assertFalse(result.is_success)
        pks.save_signed_prekey.assert_not_called()


class ReplenishOneTimePreKeysTests(unittest.TestCase):
    @patch("services.prekey_service.generate_x25519_keypair", return_value=(b"\xaa" * 32, b"\xbb" * 32))
    def test_success(self, mock_x) -> None:
        svc, ids, pks, api = _make_service()
        api.upload_one_time_prekeys.return_value = UploadPreKeysResult(True, "OK", 5)

        result = svc.replenish_one_time_prekeys("alice", "tok", count=5)

        self.assertTrue(result.is_success)
        self.assertEqual(result.uploaded, 5)
        pks.save_onetime_prekeys.assert_called_once()
        opk_arg = pks.save_onetime_prekeys.call_args[0][1]
        self.assertEqual(len(opk_arg), 5)

    @patch("services.prekey_service.generate_x25519_keypair", return_value=(b"\xaa" * 32, b"\xbb" * 32))
    def test_network_failure_skips_store(self, mock_x) -> None:
        svc, ids, pks, api = _make_service()
        api.upload_one_time_prekeys.return_value = UploadPreKeysResult(False, "Conflict")

        result = svc.replenish_one_time_prekeys("alice", "tok", count=3)

        self.assertFalse(result.is_success)
        pks.save_onetime_prekeys.assert_not_called()

    @patch("services.prekey_service.generate_x25519_keypair", return_value=(b"\xaa" * 32, b"\xbb" * 32))
    def test_does_not_read_identity_store(self, mock_x) -> None:
        svc, ids, pks, api = _make_service()
        api.upload_one_time_prekeys.return_value = UploadPreKeysResult(True, "OK", 1)

        svc.replenish_one_time_prekeys("alice", "tok", count=1)

        ids.get.assert_not_called()


if __name__ == "__main__":
    unittest.main()
