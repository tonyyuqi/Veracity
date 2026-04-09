import pytest
from starlette.websockets import WebSocketDisconnect

from conftest import FIXED_TIMESTAMP, make_prekey_bundle_registration_payload, otp_from_uri
from database import get_session
from models import QueuedPacket


def _register(client, username: str, password: str = "Password1!"):
    response = client.post(
        "/auth/register",
        json={"username": username, "password": password},
    )
    assert response.status_code == 201
    return response.json()


def _login(client, username: str, password: str, otp: str):
    return client.post(
        "/auth/login",
        json={"username": username, "password": password, "otp": otp},
    )


def _register_and_login(client, username: str, password: str = "Password1!"):
    register_data = _register(client, username=username, password=password)
    otp = otp_from_uri(register_data["otp_uri"], at_time=FIXED_TIMESTAMP)
    response = _login(client, username, password, otp)
    assert response.status_code == 200
    return register_data, response.json()


def _auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _register_device(client, username: str, access_token: str, seed: int) -> str:
    payload, _identity = make_prekey_bundle_registration_payload(seed, username=username)
    response = client.post(
        "/devices/prekey-bundles",
        json=payload,
        headers=_auth_headers(access_token),
    )
    assert response.status_code == 201
    return response.json()["device_id"]


def test_send_packet_delivers_to_online_destination(client):
    _, alice_login = _register_and_login(client, username="alice")
    _, bob_login = _register_and_login(client, username="bob")
    _register_device(client, username="alice", access_token=alice_login["access_token"], seed=1)
    _register_device(client, username="bob", access_token=bob_login["access_token"], seed=2)
    alice_headers = _auth_headers(alice_login["access_token"])

    with client.websocket_connect(f"/ws/packets?token={bob_login['access_token']}") as bob_ws:
        response = client.post(
            "/packets/send",
            json={"recipient": "bob", "payload": "hello bob"},
            headers=alice_headers,
        )

        assert response.status_code == 200
        assert response.json() == {"queued": False}

        pushed = bob_ws.receive_json()
        assert pushed["sender"] == "alice"
        assert pushed["receiver"] == "bob"
        assert pushed["payload"] == "hello bob"


def test_send_packet_reports_offline_destination(client):
    _, alice_login = _register_and_login(client, username="alice")
    _register(client, username="bob")
    _register_device(client, username="alice", access_token=alice_login["access_token"], seed=1)

    response = client.post(
        "/packets/send",
        json={"recipient": "bob", "payload": "offline ping"},
        headers=_auth_headers(alice_login["access_token"]),
    )

    assert response.status_code == 200
    assert response.json() == {"queued": True}


def test_send_packet_requires_active_device_session(client):
    _register(client, username="bob")
    _, alice_login = _register_and_login(client, username="alice")

    response = client.post(
        "/packets/send",
        json={"recipient": "bob", "payload": "hello"},
        headers=_auth_headers(alice_login["access_token"]),
    )

    assert response.status_code == 409
    assert response.json() == {"detail": "Active device session required"}


def test_packet_stream_requires_active_device_session(client):
    _, alice_login = _register_and_login(client, username="alice")

    with pytest.raises(WebSocketDisconnect) as exc_info:
        with client.websocket_connect(f"/ws/packets?token={alice_login['access_token']}"):
            pass

    assert exc_info.value.code == 1008
    assert exc_info.value.reason == "Active device session required"


def test_send_packet_rejects_missing_or_malformed_bearer_header(client):
    payload = {"recipient": "bob", "payload": "hello"}

    missing_header = client.post("/packets/send", json=payload)
    malformed_header = client.post(
        "/packets/send",
        json=payload,
        headers={"Authorization": "Token not-a-bearer-token"},
    )

    assert missing_header.status_code == 401
    assert missing_header.json() == {"detail": "Unauthorized"}
    assert malformed_header.status_code == 401
    assert malformed_header.json() == {"detail": "Unauthorized"}


def test_send_packet_rejects_recipient_with_changed_device(client):
    _, alice_login = _register_and_login(client, username="alice")
    _, bob_login = _register_and_login(client, username="bob")
    _register_device(client, username="alice", access_token=alice_login["access_token"], seed=1)
    _register_device(client, username="bob", access_token=bob_login["access_token"], seed=2)
    alice_headers = _auth_headers(alice_login["access_token"])

    first_response = client.post(
        "/packets/send",
        json={"recipient": "bob", "payload": "first hello"},
        headers=alice_headers,
    )
    assert first_response.status_code == 200

    _register_device(client, username="bob", access_token=bob_login["access_token"], seed=20)

    with client.websocket_connect(f"/ws/packets?token={bob_login['access_token']}"):
        response = client.post(
            "/packets/send",
            json={"recipient": "bob", "payload": "second hello"},
            headers=alice_headers,
        )

    assert response.status_code == 409
    assert response.json() == {
        "detail": "Recipient active device changed; refusing delivery",
    }


def test_drain_queued_packets_drops_messages_for_changed_recipient_device(client):
    _, alice_login = _register_and_login(client, username="alice")
    _, bob_login = _register_and_login(client, username="bob")
    _register_device(client, username="alice", access_token=alice_login["access_token"], seed=1)
    _register_device(client, username="bob", access_token=bob_login["access_token"], seed=2)

    queued_response = client.post(
        "/packets/send",
        json={"recipient": "bob", "payload": "offline hello"},
        headers=_auth_headers(alice_login["access_token"]),
    )
    assert queued_response.status_code == 200
    assert queued_response.json() == {"queued": True}

    _register_device(client, username="bob", access_token=bob_login["access_token"], seed=30)

    with client.websocket_connect(f"/ws/packets?token={alice_login['access_token']}") as alice_ws:
        with client.websocket_connect(f"/ws/packets?token={bob_login['access_token']}"):
            notice = alice_ws.receive_json()

    assert notice == {
        "event": "server_delivery_refused",
        "reason": "recipient_device_changed",
        "peer": "bob",
        "detail": "Recipient active device changed; refusing delivery",
    }
    with get_session() as session:
        assert session.query(QueuedPacket).count() == 0
