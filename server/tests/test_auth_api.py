from conftest import FIXED_TIMESTAMP, otp_from_uri
from database import get_session
from models import Session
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


def test_register_then_login_creates_hashed_session(client):
    register_data = _register(client)
    otp = otp_from_uri(register_data["otp_uri"], at_time=FIXED_TIMESTAMP)

    response = _login(client, "alice", "Password1!", otp)

    assert response.status_code == 200
    data = response.json()
    assert data["token_type"] == "bearer"
    assert data["user_id"] == register_data["user_id"]
    assert data["username"] == "alice"
    assert data["access_token"]

    with get_session() as session:
        db_session = session.query(Session).filter_by(user_id=register_data["user_id"]).one()
        assert db_session.token_hash == hash_token(data["access_token"])
        assert db_session.token_hash != data["access_token"]

    user = check_session_token(data["access_token"])
    assert user.user_id == register_data["user_id"]
    assert user.username == "alice"


def test_token_route_returns_authenticated_session_user(client):
    register_data = _register(client)
    otp = otp_from_uri(register_data["otp_uri"], at_time=FIXED_TIMESTAMP)
    login_response = _login(client, "alice", "Password1!", otp)
    access_token = login_response.json()["access_token"]

    response = client.get("/auth/token", headers=_auth_headers(access_token))

    assert response.status_code == 200
    data = response.json()
    assert data["user_id"] == register_data["user_id"]
    assert data["username"] == "alice"
    assert data["session_id"]


def test_token_route_rejects_missing_or_malformed_bearer_header(client):
    missing_header = client.get("/auth/token")
    assert missing_header.status_code == 401
    assert missing_header.json() == {"detail": "Unauthorized"}

    malformed_header = client.get(
        "/auth/token",
        headers={"Authorization": "Token not-a-bearer-token"},
    )
    assert malformed_header.status_code == 401
    assert malformed_header.json() == {"detail": "Unauthorized"}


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
