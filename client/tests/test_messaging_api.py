import base64
import io
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch
from urllib import error

CLIENT_ROOT = Path(__file__).resolve().parents[1]
if str(CLIENT_ROOT) not in sys.path:
    sys.path.insert(0, str(CLIENT_ROOT))

from network.messaging_api import MessagingAPI


def _mock_http_error(code: int, body: str) -> error.HTTPError:
    return error.HTTPError(
        url="http://test/packets/send",
        code=code,
        msg="",
        hdrs={},
        fp=io.BytesIO(body.encode("utf-8")),
    )


class MessagingAPITests(unittest.TestCase):
    @patch("network.messaging_api.request")
    def test_send_packet_parses_recipient_device_changed_error(self, mock_request: MagicMock) -> None:
        body = json.dumps({
            "detail": {
                "code": "recipient_device_changed",
                "peer": "bob",
                "message": "Recipient active device changed; refusing delivery",
                "device_id": "dev-2",
                "identity_signing_key": base64.b64encode(b"\x01" * 32).decode("ascii"),
                "identity_dh_key": base64.b64encode(b"\x02" * 32).decode("ascii"),
            }
        })
        mock_request.urlopen.side_effect = _mock_http_error(409, body)

        api = MessagingAPI(logged_in_username="alice", base_url="http://test")
        api._access_token_store.get_access_token = MagicMock(return_value="token")

        result = api.send_packet_to_contact("bob", "ciphertext")

        self.assertFalse(result.submitted)
        self.assertIsNotNone(result.server_refused_ack)
        self.assertEqual(result.server_refused_ack.reason, "recipient_device_changed")
        self.assertEqual(result.server_refused_ack.peer_identity.peer_username, "bob")
        self.assertEqual(result.server_refused_ack.peer_identity.peer_device_id, "dev-2")
        self.assertEqual(result.server_refused_ack.peer_identity.identity_signing_key, b"\x01" * 32)
        self.assertEqual(result.server_refused_ack.peer_identity.identity_dh_key, b"\x02" * 32)

if __name__ == "__main__":
    unittest.main()
