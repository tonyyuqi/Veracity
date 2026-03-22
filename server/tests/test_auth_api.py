from conftest import (
    FIXED_TIMESTAMP,
    make_identity_material,
    make_prekey_bundle_registration_payload,
    otp_from_uri,
    sign_session_bind,
)
from database import get_session
from models import Device, Session
from services.auth.sessions import check_session_token, hash_token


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


def test_register_then_login_creates_hashed_session(client):
    register_data, data = _register_and_login(client)
    assert data["token_type"] == "bearer"
    assert data["user_id"] == register_data["user_id"]
    assert data["username"] == "alice"
    assert data["access_token"]
    assert data["session_id"]
    assert data["device_id"] is None

    with get_session() as session:
        db_session = session.query(Session).filter_by(user_id=register_data["user_id"]).one()
        assert db_session.token_hash == hash_token(data["access_token"])
        assert db_session.token_hash != data["access_token"]

    user = check_session_token(data["access_token"])
    assert user.user_id == register_data["user_id"]
    assert user.username == "alice"
    assert user.device_id is None


def test_session_route_returns_authenticated_session_user(client):
    register_data, login_data = _register_and_login(client)
    access_token = login_data["access_token"]

    response = client.get("/auth/session", headers=_auth_headers(access_token))

    assert response.status_code == 200
    data = response.json()
    assert data["user_id"] == register_data["user_id"]
    assert data["username"] == "alice"
    assert data["session_id"]
    assert data["device_id"] is None


def test_session_routes_reject_missing_or_malformed_bearer_header(client):
    for method in (client.get, client.delete):
        missing_header = method("/auth/session")
        assert missing_header.status_code == 401
        assert missing_header.json() == {"detail": "Unauthorized"}

        malformed_header = method(
            "/auth/session",
            headers={"Authorization": "Token not-a-bearer-token"},
        )
        assert malformed_header.status_code == 401
        assert malformed_header.json() == {"detail": "Unauthorized"}

    missing_bind = client.put(
        "/auth/session/device",
        json={"device_id": "00000000-0000-0000-0000-000000000000", "bind_signature": "A" * 88},
    )
    malformed_bind = client.put(
        "/auth/session/device",
        json={"device_id": "00000000-0000-0000-0000-000000000000", "bind_signature": "A" * 88},
        headers={"Authorization": "Token not-a-bearer-token"},
    )
    assert missing_bind.status_code == 401
    assert missing_bind.json() == {"detail": "Unauthorized"}
    assert malformed_bind.status_code == 401
    assert malformed_bind.json() == {"detail": "Unauthorized"}


def test_bind_session_device_binds_existing_active_device_and_is_idempotent(client):
    register_data, first_login = _register_and_login(client)
    registration_payload, identity = make_prekey_bundle_registration_payload(1, username="alice")

    register_response = client.post(
        "/devices/prekey-bundles",
        json=registration_payload,
        headers=_auth_headers(first_login["access_token"]),
    )
    assert register_response.status_code == 201
    device_id = register_response.json()["device_id"]

    valid_otp = otp_from_uri(register_data["otp_uri"], at_time=FIXED_TIMESTAMP)
    second_login = _login(client, "alice", "Password1!", valid_otp)
    assert second_login.status_code == 200
    second_login_data = second_login.json()
    bind_payload = {
        "device_id": device_id,
        "bind_signature": sign_session_bind(
            signing_private_key=identity["signing_private_key"],
            session_id=second_login_data["session_id"],
            username="alice",
            device_id=device_id,
        ),
    }

    first_bind = client.put(
        "/auth/session/device",
        json=bind_payload,
        headers=_auth_headers(second_login_data["access_token"]),
    )
    second_bind = client.put(
        "/auth/session/device",
        json=bind_payload,
        headers=_auth_headers(second_login_data["access_token"]),
    )

    assert first_bind.status_code == 200
    assert second_bind.status_code == 200
    assert first_bind.json()["device_id"] == device_id
    assert second_bind.json()["device_id"] == device_id

    revoked_original = client.get("/auth/session", headers=_auth_headers(first_login["access_token"]))
    assert revoked_original.status_code == 401

    rebound_session = client.get("/auth/session", headers=_auth_headers(second_login_data["access_token"]))
    assert rebound_session.status_code == 200
    assert rebound_session.json()["device_id"] == device_id


def test_bind_session_device_rejects_invalid_signature(client):
    register_data, first_login = _register_and_login(client)
    registration_payload, _identity = make_prekey_bundle_registration_payload(1, username="alice")

    register_response = client.post(
        "/devices/prekey-bundles",
        json=registration_payload,
        headers=_auth_headers(first_login["access_token"]),
    )
    assert register_response.status_code == 201
    device_id = register_response.json()["device_id"]

    valid_otp = otp_from_uri(register_data["otp_uri"], at_time=FIXED_TIMESTAMP)
    second_login = _login(client, "alice", "Password1!", valid_otp)
    assert second_login.status_code == 200
    second_login_data = second_login.json()
    wrong_identity = make_identity_material(99)

    response = client.put(
        "/auth/session/device",
        json={
            "device_id": device_id,
            "bind_signature": sign_session_bind(
                signing_private_key=wrong_identity["signing_private_key"],
                session_id=second_login_data["session_id"],
                username="alice",
                device_id=device_id,
            ),
        },
        headers=_auth_headers(second_login_data["access_token"]),
    )

    assert response.status_code == 422
    assert response.json() == {"detail": "Invalid device bind signature"}


def test_bind_session_device_rejects_different_device_when_already_bound(client):
    register_data, first_login = _register_and_login(client)
    first_payload, first_identity = make_prekey_bundle_registration_payload(1, username="alice")

    first_register = client.post(
        "/devices/prekey-bundles",
        json=first_payload,
        headers=_auth_headers(first_login["access_token"]),
    )
    assert first_register.status_code == 201
    first_device_id = first_register.json()["device_id"]

    valid_otp = otp_from_uri(register_data["otp_uri"], at_time=FIXED_TIMESTAMP)
    second_login = _login(client, "alice", "Password1!", valid_otp)
    assert second_login.status_code == 200
    second_login_data = second_login.json()
    bind_payload = {
        "device_id": first_device_id,
        "bind_signature": sign_session_bind(
            signing_private_key=first_identity["signing_private_key"],
            session_id=second_login_data["session_id"],
            username="alice",
            device_id=first_device_id,
        ),
    }
    bind_response = client.put(
        "/auth/session/device",
        json=bind_payload,
        headers=_auth_headers(second_login_data["access_token"]),
    )
    assert bind_response.status_code == 200

    second_payload, second_identity = make_prekey_bundle_registration_payload(20, username="alice")
    with get_session() as session:
        session.query(Device).filter_by(id=first_device_id).update(
            {Device.is_active: False},
            synchronize_session=False,
        )
        session.add(
            Device(
                user_id=register_data["user_id"],
                is_active=True,
                ik_pub_sig=second_payload["identity_signing_key"],
                ik_pub_dh=second_payload["identity_dh_key"],
            )
        )
        session.flush()
        second_device = session.query(Device).filter_by(
            user_id=register_data["user_id"],
            is_active=True,
            ik_pub_sig=second_payload["identity_signing_key"],
        ).one()
        second_device_id = second_device.id

    different_device_bind = client.put(
        "/auth/session/device",
        json={
            "device_id": second_device_id,
            "bind_signature": sign_session_bind(
                signing_private_key=second_identity["signing_private_key"],
                session_id=second_login_data["session_id"],
                username="alice",
                device_id=second_device_id,
            ),
        },
        headers=_auth_headers(second_login_data["access_token"]),
    )

    assert different_device_bind.status_code == 409
    assert different_device_bind.json() == {"detail": "Active device session already established"}


def test_delete_session_revokes_only_current_bearer_token(client):
    register_data, first_login = _register_and_login(client)
    valid_otp = otp_from_uri(register_data["otp_uri"], at_time=FIXED_TIMESTAMP)
    second_login_response = _login(client, "alice", "Password1!", valid_otp)
    assert second_login_response.status_code == 200

    first_token = first_login["access_token"]
    second_token = second_login_response.json()["access_token"]

    response = client.delete("/auth/session", headers=_auth_headers(first_token))
    assert response.status_code == 204
    assert response.content == b""

    revoked_session = client.get("/auth/session", headers=_auth_headers(first_token))
    assert revoked_session.status_code == 401
    assert revoked_session.json() == {"detail": "Unauthorized"}

    active_session = client.get("/auth/session", headers=_auth_headers(second_token))
    assert active_session.status_code == 200
    assert active_session.json()["user_id"] == register_data["user_id"]


def test_delete_session_rejects_reuse_of_revoked_token(client):
    _, login_data = _register_and_login(client)
    access_token = login_data["access_token"]

    first_logout = client.delete("/auth/session", headers=_auth_headers(access_token))
    assert first_logout.status_code == 204

    second_logout = client.delete("/auth/session", headers=_auth_headers(access_token))
    assert second_logout.status_code == 401
    assert second_logout.json() == {"detail": "Unauthorized"}


def test_login_rejects_bad_password_and_bad_otp(client):
    register_data = _register(client)
    valid_otp = otp_from_uri(register_data["otp_uri"], at_time=FIXED_TIMESTAMP)

    bad_password = _login(client, "alice", "wrong-password", valid_otp)
    assert bad_password.status_code == 401
    assert bad_password.json() == {"detail": "Invalid credentials"}

    bad_otp = _login(client, "alice", "Password1!", "123456")
    assert bad_otp.status_code == 401
    assert bad_otp.json() == {"detail": "Invalid credentials"}


def test_login_rate_limit_blocks_after_failures_and_success_clears(client):
    register_data = _register(client)
    valid_otp = otp_from_uri(register_data["otp_uri"], at_time=FIXED_TIMESTAMP)

    for _ in range(4):
        response = _login(client, "alice", "wrong-password", valid_otp)
        assert response.status_code == 401

    success = _login(client, "alice", "Password1!", valid_otp)
    assert success.status_code == 200

    for _ in range(5):
        response = _login(client, "alice", "wrong-password", valid_otp)
        assert response.status_code == 401

    blocked = _login(client, "alice", "Password1!", valid_otp)
    assert blocked.status_code == 429
    assert blocked.json() == {"detail": "Too many login attempts"}


def test_login_invalid_payload_returns_422(client):
    response = client.post(
        "/auth/login",
        json={"username": "alice", "password": "Password1!", "otp": "12ab56"},
    )

    assert response.status_code == 422
