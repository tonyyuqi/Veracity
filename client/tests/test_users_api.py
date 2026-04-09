import io
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch
from urllib import error

CLIENT_ROOT = Path(__file__).resolve().parents[1]
if str(CLIENT_ROOT) not in sys.path:
    sys.path.insert(0, str(CLIENT_ROOT))

from network.users_api import UsersAPI


def _mock_response(body: str, status: int = 200) -> MagicMock:
    mock = MagicMock()
    mock.read.return_value = body.encode("utf-8")
    mock.status = status
    mock.__enter__ = lambda s: s
    mock.__exit__ = MagicMock(return_value=False)
    return mock


def _mock_http_error(code: int, body: str = "") -> error.HTTPError:
    return error.HTTPError(
        url="http://test/users/exists",
        code=code,
        msg="",
        hdrs={},
        fp=io.BytesIO(body.encode("utf-8")),
    )


class UsersAPITests(unittest.TestCase):
    @patch("network.users_api.request")
    def test_user_exists_success(self, mock_request: MagicMock) -> None:
        mock_request.urlopen.return_value = _mock_response('{"username":"bob","exists":true}')

        result = UsersAPI(base_url="http://test").request_user_existence("token", "bob")

        self.assertTrue(result.is_success)
        self.assertTrue(result.exists)
        self.assertEqual(result.username, "bob")

    @patch("network.users_api.request")
    def test_user_missing_success(self, mock_request: MagicMock) -> None:
        mock_request.urlopen.return_value = _mock_response('{"username":"ghost","exists":false}')

        result = UsersAPI(base_url="http://test").request_user_existence("token", "ghost")

        self.assertTrue(result.is_success)
        self.assertFalse(result.exists)
        self.assertEqual(result.username, "ghost")

    @patch("network.users_api.request")
    def test_unauthorized_lookup(self, mock_request: MagicMock) -> None:
        mock_request.urlopen.side_effect = _mock_http_error(401, '{"detail":"Unauthorized"}')

        result = UsersAPI(base_url="http://test").request_user_existence("token", "bob")

        self.assertFalse(result.is_success)
        self.assertEqual(result.message, "Session expired or invalid.")

    @patch("network.users_api.request")
    def test_validation_error_detail(self, mock_request: MagicMock) -> None:
        mock_request.urlopen.side_effect = _mock_http_error(422, '{"detail":"query.username: String should match pattern"}')

        result = UsersAPI(base_url="http://test").request_user_existence("token", "Bob")

        self.assertFalse(result.is_success)
        self.assertIn("query.username", result.message)

    @patch("network.users_api.request")
    def test_network_failure(self, mock_request: MagicMock) -> None:
        mock_request.urlopen.side_effect = error.URLError("offline")

        result = UsersAPI(base_url="http://test").request_user_existence("token", "bob")

        self.assertFalse(result.is_success)
        self.assertEqual(result.message, "Cannot connect to server.")


if __name__ == "__main__":
    unittest.main()
