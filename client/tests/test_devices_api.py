import io
import json
import os
import sys
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, patch
from urllib import error

CLIENT_ROOT = __import__("pathlib").Path(__file__).resolve().parents[1]
if str(CLIENT_ROOT) not in sys.path:
    sys.path.insert(0, str(CLIENT_ROOT))

from network.devices_api import DevicesAPI, RegisterBundleResult, ReplaceKeyResult, UploadPreKeysResult


def _mock_response(body: str, status: int = 200) -> MagicMock:
    mock = MagicMock()
    mock.read.return_value = body.encode("utf-8")
    mock.status = status
    mock.__enter__ = lambda s: s
    mock.__exit__ = MagicMock(return_value=False)
    return mock


def _mock_http_error(code: int, body: str = "") -> error.HTTPError:
    return error.HTTPError(
        url="http://test/devices/prekey-bundles",
        code=code,
        msg="",
        hdrs={},
        fp=io.BytesIO(body.encode("utf-8")),
    )


# Fixed test data
_TOKEN = "test-access-token"
_SIGNING_PUB = os.urandom(32)
_DH_PUB = os.urandom(32)
_SPK_ID = "550e8400-e29b-41d4-a716-446655440000"
_SPK_PUB = os.urandom(32)
_SPK_EXPIRES = datetime(2030, 1, 1, tzinfo=timezone.utc)
_SIGNATURE = os.urandom(64)
_OTP_PREKEYS = [("otp-id-1", os.urandom(32)), ("otp-id-2", os.urandom(32))]


def _call_register(api: DevicesAPI) -> RegisterBundleResult:
    return api.register_prekey_bundle(
        _TOKEN, _SIGNING_PUB, _DH_PUB, _SPK_ID, _SPK_PUB, _SPK_EXPIRES, _SIGNATURE, _OTP_PREKEYS,
    )


class SuccessTests(unittest.TestCase):
    @patch("network.devices_api.request")
    def test_successful_registration(self, mock_request: MagicMock) -> None:
        mock_request.urlopen.return_value = _mock_response('{"device_id": "dev-123"}')
        mock_request.Request = MagicMock(return_value=MagicMock())

        result = _call_register(DevicesAPI(base_url="http://test"))

        self.assertTrue(result.is_success)
        self.assertEqual(result.device_id, "dev-123")

    @patch("network.devices_api.request")
    def test_payload_structure(self, mock_request: MagicMock) -> None:
        mock_request.urlopen.return_value = _mock_response('{"device_id": "dev-1"}')

        captured_request = None
        original_request = __import__("urllib").request.Request

        def capture_request(*args, **kwargs):
            nonlocal captured_request
            captured_request = kwargs
            return MagicMock()

        mock_request.Request = capture_request
        _call_register(DevicesAPI(base_url="http://test"))

        self.assertEqual(captured_request["url"], "http://test/devices/prekey-bundles")
        self.assertEqual(captured_request["method"], "POST")
        self.assertEqual(captured_request["headers"]["Content-Type"], "application/json")

        body = json.loads(captured_request["data"].decode("utf-8"))
        self.assertIn("identity_signing_key", body)
        self.assertIn("identity_dh_key", body)
        self.assertIn("signed_prekey", body)
        self.assertIn("bundle_signature", body)
        self.assertIn("one_time_prekeys", body)
        self.assertEqual(len(body["one_time_prekeys"]), 2)
        self.assertEqual(body["signed_prekey"]["id"], _SPK_ID)
        self.assertEqual(body["signed_prekey"]["expires_at"], "2030-01-01T00:00:00Z")

    @patch("network.devices_api.request")
    def test_auth_header(self, mock_request: MagicMock) -> None:
        mock_request.urlopen.return_value = _mock_response('{"device_id": "dev-1"}')

        captured_headers = None

        def capture_request(*args, **kwargs):
            nonlocal captured_headers
            captured_headers = kwargs.get("headers", {})
            return MagicMock()

        mock_request.Request = capture_request
        _call_register(DevicesAPI(base_url="http://test"))

        self.assertEqual(captured_headers["Authorization"], f"Bearer {_TOKEN}")

    @patch("network.devices_api.request")
    def test_non_dict_json_response(self, mock_request: MagicMock) -> None:
        mock_request.urlopen.return_value = _mock_response('["not", "a", "dict"]')
        mock_request.Request = MagicMock(return_value=MagicMock())

        result = _call_register(DevicesAPI(base_url="http://test"))

        self.assertFalse(result.is_success)
        self.assertIn("Unexpected", result.message)

    @patch("network.devices_api.request")
    def test_empty_response_body_asserts(self, mock_request: MagicMock) -> None:
        mock_request.urlopen.return_value = _mock_response("")
        mock_request.Request = MagicMock(return_value=MagicMock())

        with self.assertRaises(AssertionError):
            _call_register(DevicesAPI(base_url="http://test"))


class ErrorHandlingTests(unittest.TestCase):
    @patch("network.devices_api.request")
    def test_401_unauthorized(self, mock_request: MagicMock) -> None:
        mock_request.urlopen.side_effect = _mock_http_error(401, '{"detail": "Unauthorized"}')
        mock_request.Request = MagicMock(return_value=MagicMock())

        result = _call_register(DevicesAPI(base_url="http://test"))

        self.assertFalse(result.is_success)
        self.assertIn("Unauthorized", result.message)

    @patch("network.devices_api.request")
    def test_409_conflict(self, mock_request: MagicMock) -> None:
        mock_request.urlopen.side_effect = _mock_http_error(409, '{"detail": "Resource conflict"}')
        mock_request.Request = MagicMock(return_value=MagicMock())

        result = _call_register(DevicesAPI(base_url="http://test"))

        self.assertFalse(result.is_success)
        self.assertIn("Resource conflict", result.message)

    @patch("network.devices_api.request")
    def test_422_with_detail(self, mock_request: MagicMock) -> None:
        mock_request.urlopen.side_effect = _mock_http_error(
            422, '{"detail": "Invalid bundle signature"}',
        )
        mock_request.Request = MagicMock(return_value=MagicMock())

        result = _call_register(DevicesAPI(base_url="http://test"))

        self.assertFalse(result.is_success)
        self.assertIn("Invalid bundle signature", result.message)

    @patch("network.devices_api.request")
    def test_500_server_error(self, mock_request: MagicMock) -> None:
        mock_request.urlopen.side_effect = _mock_http_error(500)
        mock_request.Request = MagicMock(return_value=MagicMock())

        result = _call_register(DevicesAPI(base_url="http://test"))

        self.assertFalse(result.is_success)
        self.assertIn("server error", result.message.lower())

    @patch("network.devices_api.request")
    def test_network_error(self, mock_request: MagicMock) -> None:
        mock_request.urlopen.side_effect = error.URLError("Connection refused")
        mock_request.Request = MagicMock(return_value=MagicMock())

        result = _call_register(DevicesAPI(base_url="http://test"))

        self.assertFalse(result.is_success)
        self.assertIn("Cannot connect", result.message)

    @patch("network.devices_api.request")
    def test_timeout(self, mock_request: MagicMock) -> None:
        mock_request.urlopen.side_effect = TimeoutError()
        mock_request.Request = MagicMock(return_value=MagicMock())

        result = _call_register(DevicesAPI(base_url="http://test"))

        self.assertFalse(result.is_success)
        self.assertIn("Cannot connect", result.message)


class EncodingTests(unittest.TestCase):
    @patch("network.devices_api.request")
    def test_base64_correctness(self, mock_request: MagicMock) -> None:
        mock_request.urlopen.return_value = _mock_response('{"device_id": "d"}')

        captured_data = None

        def capture_request(*args, **kwargs):
            nonlocal captured_data
            captured_data = kwargs.get("data")
            return MagicMock()

        mock_request.Request = capture_request
        known_key = b"\x00" * 32
        api = DevicesAPI(base_url="http://test")
        api.register_prekey_bundle(
            _TOKEN, known_key, known_key, _SPK_ID, known_key, _SPK_EXPIRES, b"\x00" * 64,
            [("id-1", known_key)],
        )

        body = json.loads(captured_data.decode("utf-8"))
        self.assertEqual(body["identity_signing_key"], "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=")
        self.assertEqual(len(body["identity_signing_key"]), 44)

    @patch("network.devices_api.request")
    def test_datetime_timezone_conversion(self, mock_request: MagicMock) -> None:
        mock_request.urlopen.return_value = _mock_response('{"device_id": "d"}')

        captured_data = None

        def capture_request(*args, **kwargs):
            nonlocal captured_data
            captured_data = kwargs.get("data")
            return MagicMock()

        mock_request.Request = capture_request
        plus8_time = datetime(2030, 6, 15, 12, 0, 0, tzinfo=timezone(timedelta(hours=8)))
        api = DevicesAPI(base_url="http://test")
        api.register_prekey_bundle(
            _TOKEN, _SIGNING_PUB, _DH_PUB, _SPK_ID, _SPK_PUB, plus8_time, _SIGNATURE, _OTP_PREKEYS,
        )

        body = json.loads(captured_data.decode("utf-8"))
        self.assertEqual(body["signed_prekey"]["expires_at"], "2030-06-15T04:00:00Z")


class ReplaceSignedPreKeyTests(unittest.TestCase):
    def _call_replace(self, api: DevicesAPI) -> ReplaceKeyResult:
        return api.replace_signed_prekey(
            _TOKEN, _SPK_ID, _SPK_PUB, _SPK_EXPIRES, _SIGNATURE,
        )

    @patch("network.devices_api.request")
    def test_success_204(self, mock_request: MagicMock) -> None:
        mock_request.urlopen.return_value = _mock_response("")
        mock_request.Request = MagicMock(return_value=MagicMock())

        result = self._call_replace(DevicesAPI(base_url="http://test"))

        self.assertTrue(result.is_success)
        self.assertIn("rotated", result.message.lower())

    @patch("network.devices_api.request")
    def test_payload_structure(self, mock_request: MagicMock) -> None:
        mock_request.urlopen.return_value = _mock_response("")

        captured = None

        def capture_request(*args, **kwargs):
            nonlocal captured
            captured = kwargs
            return MagicMock()

        mock_request.Request = capture_request
        self._call_replace(DevicesAPI(base_url="http://test"))

        self.assertEqual(captured["url"], "http://test/devices/prekey-bundles/signed-prekey")
        self.assertEqual(captured["method"], "PUT")

        body = json.loads(captured["data"].decode("utf-8"))
        self.assertIn("signed_prekey", body)
        self.assertIn("bundle_signature", body)
        self.assertNotIn("identity_signing_key", body)

    @patch("network.devices_api.request")
    def test_401_unauthorized(self, mock_request: MagicMock) -> None:
        mock_request.urlopen.side_effect = _mock_http_error(401)
        mock_request.Request = MagicMock(return_value=MagicMock())

        result = self._call_replace(DevicesAPI(base_url="http://test"))

        self.assertFalse(result.is_success)
        self.assertIn("Unauthorized", result.message)

    @patch("network.devices_api.request")
    def test_422_with_detail(self, mock_request: MagicMock) -> None:
        mock_request.urlopen.side_effect = _mock_http_error(
            422, '{"detail": "Invalid bundle signature"}',
        )
        mock_request.Request = MagicMock(return_value=MagicMock())

        result = self._call_replace(DevicesAPI(base_url="http://test"))

        self.assertFalse(result.is_success)
        self.assertIn("Invalid bundle signature", result.message)


class UploadOneTimePreKeysTests(unittest.TestCase):
    def _call_upload(self, api: DevicesAPI) -> UploadPreKeysResult:
        return api.upload_one_time_prekeys(_TOKEN, _OTP_PREKEYS)

    @patch("network.devices_api.request")
    def test_success_with_count(self, mock_request: MagicMock) -> None:
        mock_request.urlopen.return_value = _mock_response('{"uploaded": 5}')
        mock_request.Request = MagicMock(return_value=MagicMock())

        result = self._call_upload(DevicesAPI(base_url="http://test"))

        self.assertTrue(result.is_success)
        self.assertEqual(result.uploaded, 5)

    @patch("network.devices_api.request")
    def test_payload_structure(self, mock_request: MagicMock) -> None:
        mock_request.urlopen.return_value = _mock_response('{"uploaded": 2}')

        captured = None

        def capture_request(*args, **kwargs):
            nonlocal captured
            captured = kwargs
            return MagicMock()

        mock_request.Request = capture_request
        self._call_upload(DevicesAPI(base_url="http://test"))

        self.assertEqual(captured["url"], "http://test/devices/prekey-bundles/one-time-prekeys")
        self.assertEqual(captured["method"], "POST")

        body = json.loads(captured["data"].decode("utf-8"))
        self.assertEqual(len(body["one_time_prekeys"]), 2)
        self.assertNotIn("signed_prekey", body)

    @patch("network.devices_api.request")
    def test_409_conflict(self, mock_request: MagicMock) -> None:
        mock_request.urlopen.side_effect = _mock_http_error(409, '{"detail": "Duplicate prekey id"}')
        mock_request.Request = MagicMock(return_value=MagicMock())

        result = self._call_upload(DevicesAPI(base_url="http://test"))

        self.assertFalse(result.is_success)
        self.assertIn("Duplicate prekey id", result.message)

    @patch("network.devices_api.request")
    def test_network_error(self, mock_request: MagicMock) -> None:
        mock_request.urlopen.side_effect = error.URLError("Connection refused")
        mock_request.Request = MagicMock(return_value=MagicMock())

        result = self._call_upload(DevicesAPI(base_url="http://test"))

        self.assertFalse(result.is_success)
        self.assertIn("Cannot connect", result.message)


if __name__ == "__main__":
    unittest.main()
