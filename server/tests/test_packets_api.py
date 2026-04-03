from conftest import FIXED_TIMESTAMP, otp_from_uri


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


def test_send_packet_delivers_to_online_destination(client):
    _, alice_login = _register_and_login(client, username="alice")
    _, bob_login = _register_and_login(client, username="bob")
    alice_headers = _auth_headers(alice_login["access_token"])

    with client.websocket_connect(f"/ws/packets?token={bob_login['access_token']}") as bob_ws:
        response = client.post(
            "/packets/send",
            json={"sender": "bob", "payload": "hello bob"},
            headers=alice_headers,
        )

        assert response.status_code == 200
        assert response.json() == {"delivered": True, "delivered_connections": 1}

        pushed = bob_ws.receive_json()
        assert pushed["sender"] == "alice"
        assert pushed["receiver"] == "bob"
        assert pushed["payload"] == "hello bob"


def test_send_packet_reports_offline_destination(client):
    _, alice_login = _register_and_login(client, username="alice")
    _register(client, username="bob")

    response = client.post(
        "/packets/send",
        json={"sender": "bob", "payload": "offline ping"},
        headers=_auth_headers(alice_login["access_token"]),
    )

    assert response.status_code == 200
    assert response.json() == {"delivered": False, "delivered_connections": 0}


def test_send_packet_rejects_missing_or_malformed_bearer_header(client):
    payload = {"sender": "bob", "payload": "hello"}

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
