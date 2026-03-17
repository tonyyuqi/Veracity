import base64
import threading

from sqlalchemy import func

from config import cfg
from conftest import FIXED_TIMESTAMP, otp_from_uri
from database import get_session
from models import Device, OneTimePrekey
from services import devices as devices_service


def _register(client, username: str, password: str = "Password1!"):
    return client.post(
        "/auth/register",
        json={"username": username, "password": password},
    )


def _login(client, username: str, password: str, otp: str):
    return client.post(
        "/auth/login",
        json={"username": username, "password": password, "otp": otp},
    )


def _register_and_login(client, username: str, password: str = "Password1!"):
    register_response = _register(client, username=username, password=password)
    assert register_response.status_code == 201
    register_data = register_response.json()
    otp = otp_from_uri(register_data["otp_uri"], at_time=FIXED_TIMESTAMP)

    login_response = _login(client, username, password, otp)
    assert login_response.status_code == 200
    return register_data, login_response.json()


def _auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _b64_bytes(seed: int, length: int) -> str:
    return base64.b64encode(bytes([seed]) * length).decode()


def _device_payload(opk_pubs: list[str]) -> dict[str, object]:
    return {
        "ik_pub": _b64_bytes(1, 32),
        "spk_pub": _b64_bytes(2, 32),
        "spk_sig": _b64_bytes(3, 64),
        "opk_pubs": opk_pubs,
    }


def test_concurrent_claims_do_not_return_same_opk(client):
    _, bob_login = _register_and_login(client, username="bob")
    bob_headers = _auth_headers(bob_login["access_token"])

    register_device = client.post(
        "/devices",
        json=_device_payload([_b64_bytes(4, 32)]),
        headers=bob_headers,
    )
    assert register_device.status_code == 201

    barrier = threading.Barrier(2)
    results = []
    errors = []

    def worker():
        try:
            barrier.wait()
            results.append(devices_service.claim_key_bundle("bob"))
        except Exception as exc:  # pragma: no cover - this path is asserted below
            errors.append(exc)

    first_thread = threading.Thread(target=worker)
    second_thread = threading.Thread(target=worker)
    first_thread.start()
    second_thread.start()
    first_thread.join()
    second_thread.join()

    assert errors == []
    assert len(results) == 2

    opk_ids = [bundle.opk_id for bundle in results]
    # With exactly one available OPK, concurrent claims should yield one winner and one null.
    assert opk_ids.count(None) == 1
    assert len([opk_id for opk_id in opk_ids if opk_id is not None]) == 1


def test_duplicate_opk_pub_is_not_accepted_across_uploads(client):
    register_data, login_data = _register_and_login(client, username="alice")
    token_headers = _auth_headers(login_data["access_token"])
    duplicate_opk = _b64_bytes(9, 32)

    register_response = client.post(
        "/devices",
        json=_device_payload([duplicate_opk]),
        headers=token_headers,
    )
    assert register_response.status_code == 201

    second_upload = client.post(
        "/devices/onetime-prekeys",
        json={"opk_pubs": [duplicate_opk]},
        headers=token_headers,
    )
    assert second_upload.status_code == 409
    assert second_upload.json() == {"detail": "Resource conflict"}

    with get_session() as session:
        device = session.query(Device).filter_by(user_id=register_data["user_id"], is_active=True).one()
        duplicate_count = session.query(func.count(OneTimePrekey.id)).filter(
            OneTimePrekey.device_id == device.id,
            OneTimePrekey.public_key == duplicate_opk,
        ).scalar()
        assert duplicate_count == 1


def test_registration_is_rate_limited(client):
    attempts = cfg.auth.register_rate_limit_attempts
    statuses = []

    for index in range(attempts):
        response = _register(
            client,
            username=f"rate_user_{index}",
            password="Password1!",
        )
        statuses.append(response.status_code)
        assert response.status_code == 201

    blocked = _register(
        client,
        username=f"rate_user_{attempts}",
        password="Password1!",
    )

    assert statuses == [201] * attempts
    assert blocked.status_code == 429
    assert blocked.json() == {"detail": "Too many attempts"}
