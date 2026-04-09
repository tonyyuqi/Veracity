import io
import json
import sys
import unittest
from unittest.mock import MagicMock, patch
from urllib import error

CLIENT_ROOT = __import__("pathlib").Path(__file__).resolve().parents[1]
if str(CLIENT_ROOT) not in sys.path:
    sys.path.insert(0, str(CLIENT_ROOT))

from network.auth_api import AuthAPI


def _mock_response(body: str, status: int = 200) -> MagicMock:
    mock = MagicMock()
    mock.read.return_value = body.encode("utf-8")
    mock.status = status
    mock.__enter__ = lambda s: s
    mock.__exit__ = MagicMock(return_value=False)
    return mock


def _mock_http_error(code: int, body: str = "") -> error.HTTPError:
    return error.HTTPError(
        url="http://test/auth/session/device",
        code=code,
        msg="",
        hdrs={},
        fp=io.BytesIO(body.encode("utf-8")),
    )


class BindSessionDeviceTests(unittest.TestCase):
    @patch("network.auth_api.request")
    def test_successful_bind_returns_session_payload(self, mock_request: MagicMock) -> None:
        mock_request.urlopen.return_value = _mock_response(
            '{"user_id":"u1","username":"alice","session_id":"s1","device_id":"d1"}'
        )

        result = AuthAPI(base_url="http://test").request_bind_session_device(
            access_token="token",
            device_id="d1",
            bind_signature="sig",
        )

        self.assertTrue(result.is_success)
        self.assertEqual(result.data["session_id"], "s1")
        self.assertEqual(result.data["device_id"], "d1")

    @patch("network.auth_api.request")
    def test_bind_request_shape(self, mock_request: MagicMock) -> None:
        mock_request.urlopen.return_value = _mock_response(
            '{"user_id":"u1","username":"alice","session_id":"s1","device_id":"d1"}'
        )

        captured_request = None

        def capture_request(*args, **kwargs):
            nonlocal captured_request
            captured_request = kwargs
            return MagicMock()

        mock_request.Request = capture_request
        AuthAPI(base_url="http://test").request_bind_session_device(
            access_token="token",
            device_id="d1",
            bind_signature="sig",
        )

        self.assertEqual(captured_request["url"], "http://test/auth/session/device")
        self.assertEqual(captured_request["method"], "PUT")
        self.assertEqual(captured_request["headers"]["Authorization"], "Bearer token")
        body = json.loads(captured_request["data"].decode("utf-8"))
        self.assertEqual(body, {"device_id": "d1", "bind_signature": "sig"})

    @patch("network.auth_api.request")
    def test_bind_reports_validation_error_detail(self, mock_request: MagicMock) -> None:
        mock_request.urlopen.side_effect = _mock_http_error(422, '{"detail":"Invalid device bind signature"}')
        mock_request.Request = MagicMock(return_value=MagicMock())

        result = AuthAPI(base_url="http://test").request_bind_session_device(
            access_token="token",
            device_id="d1",
            bind_signature="sig",
        )

        self.assertFalse(result.is_success)
        self.assertEqual(result.message, "Invalid device bind signature")
        self.assertEqual(result.status_code, 422)


if __name__ == "__main__":
    unittest.main()
