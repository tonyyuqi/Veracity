from conftest import FIXED_TIMESTAMP, make_prekey_bundle_registration_payload, otp_from_uri


def _register(client, username="alice", password="Password1!"):
    response = client.post(
        "/auth/register",
        json={"username": username, "password": password},
    )
    assert response.status_code == 201
    return response.json()


def _login(client, username, password, otp):
    return client.post(
        "/auth/login",
        json={"username": username, "password": password, "otp": otp},
    )


def _auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _register_and_login(client, username="alice", password="Password1!"):
    register_data = _register(client, username=username, password=password)
    otp = otp_from_uri(register_data["otp_uri"], at_time=FIXED_TIMESTAMP)
    response = _login(client, username, password, otp)
    assert response.status_code == 200
    return register_data, response.json()


def test_users_exists_returns_true_for_existing_account(client):
    _register(client, username="alice")
    _, login_data = _register_and_login(client, username="bob")

    response = client.get(
        "/users/exists",
        params={"username": "alice"},
        headers=_auth_headers(login_data["access_token"]),
    )

    assert response.status_code == 200
    assert response.json() == {"username": "alice", "exists": True}


def test_users_exists_returns_false_for_missing_account(client):
    _, login_data = _register_and_login(client, username="alice")

    response = client.get(
        "/users/exists",
        params={"username": "bob"},
        headers=_auth_headers(login_data["access_token"]),
    )

    assert response.status_code == 200
    assert response.json() == {"username": "bob", "exists": False}


def test_users_exists_reports_existing_account_without_device_material(client):
    _register(client, username="alice")
    _, login_data = _register_and_login(client, username="bob")

    response = client.get(
        "/users/exists",
        params={"username": "alice"},
        headers=_auth_headers(login_data["access_token"]),
    )

    assert response.status_code == 200
    assert response.json() == {"username": "alice", "exists": True}


def test_users_exists_is_independent_from_prekey_bundle_availability(client):
    _register_and_login(client, username="alice")
    _, bob_login = _register_and_login(client, username="bob")

    payload, _identity = make_prekey_bundle_registration_payload(1, username="bob")
    register_response = client.post(
        "/devices/prekey-bundles",
        json=payload,
        headers=_auth_headers(bob_login["access_token"]),
    )
    assert register_response.status_code == 201

    response = client.get(
        "/users/exists",
        params={"username": "bob"},
        headers=_auth_headers(bob_login["access_token"]),
    )

    assert response.status_code == 200
    assert response.json() == {"username": "bob", "exists": True}


def test_users_exists_rejects_missing_or_malformed_bearer_header(client):
    missing_header = client.get("/users/exists", params={"username": "alice"})
    malformed_header = client.get(
        "/users/exists",
        params={"username": "alice"},
        headers={"Authorization": "Token not-a-bearer-token"},
    )

    assert missing_header.status_code == 401
    assert missing_header.json() == {"detail": "Unauthorized"}
    assert malformed_header.status_code == 401
    assert malformed_header.json() == {"detail": "Unauthorized"}


def test_users_exists_rejects_invalid_username_format(client):
    _, login_data = _register_and_login(client, username="alice")

    response = client.get(
        "/users/exists",
        params={"username": "Alice"},
        headers=_auth_headers(login_data["access_token"]),
    )

    assert response.status_code == 422
