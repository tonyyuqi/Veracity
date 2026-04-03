import threading

from sqlalchemy import func

from config import cfg
from conftest import (
    FIXED_TIMESTAMP,
    deterministic_uuid,
    make_one_time_prekey_payload,
    make_prekey_bundle_registration_payload,
    otp_from_uri,
)
from database import get_session
from models import Device, OneTimePrekey, User
from services import devices as devices_service
from services.auth.rate_limit import register_rate_limiter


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


def test_concurrent_claims_do_not_return_same_opk(client):
    _, bob_login = _register_and_login(client, username="bob")
    bob_headers = _auth_headers(bob_login["access_token"])
    payload, _identity = make_prekey_bundle_registration_payload(1, username="bob", opk_count=1)

    register_device = client.post(
        "/devices/prekey-bundles",
        json=payload,
        headers=bob_headers,
    )
    assert register_device.status_code == 201

    barrier = threading.Barrier(2)
    results = []
    errors = []

    def worker():
        try:
            barrier.wait()
            results.append(devices_service.claim_prekey_bundle("bob"))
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

    opk_ids = [bundle.one_time_prekey.id if bundle.one_time_prekey is not None else None for bundle in results]
    assert opk_ids.count(None) == 1
    assert len([opk_id for opk_id in opk_ids if opk_id is not None]) == 1


def test_duplicate_one_time_prekeys_are_not_accepted_across_uploads(client):
    register_data, login_data = _register_and_login(client, username="alice")
    token_headers = _auth_headers(login_data["access_token"])
    duplicate_prekey = make_one_time_prekey_payload(9, prekey_id=deterministic_uuid("opk:duplicate"))

    register_payload, _identity = make_prekey_bundle_registration_payload(
        1,
        username="alice",
        opk_count=1,
    )
    register_payload["one_time_prekeys"] = [duplicate_prekey]

    register_response = client.post(
        "/devices/prekey-bundles",
        json=register_payload,
        headers=token_headers,
    )
    assert register_response.status_code == 201

    duplicate_id_upload = client.post(
        "/devices/prekey-bundles/one-time-prekeys",
        json={
            "one_time_prekeys": [
                {
                    "id": duplicate_prekey["id"],
                    "public_key": make_one_time_prekey_payload(
                        10,
                        prekey_id=deterministic_uuid("opk:fresh"),
                    )["public_key"],
                }
            ]
        },
        headers=token_headers,
    )
    duplicate_key_upload = client.post(
        "/devices/prekey-bundles/one-time-prekeys",
        json={
            "one_time_prekeys": [
                {
                    "id": deterministic_uuid("opk:fresh:2"),
                    "public_key": duplicate_prekey["public_key"],
                }
            ]
        },
        headers=token_headers,
    )
    assert duplicate_id_upload.status_code == 409
    assert duplicate_id_upload.json() == {"detail": "Resource conflict"}
    assert duplicate_key_upload.status_code == 409
    assert duplicate_key_upload.json() == {"detail": "Resource conflict"}

    with get_session() as session:
        user = session.query(User).filter_by(id=register_data["user_id"]).one()
        device = session.query(Device).filter_by(id=user.active_device_id).one()
        duplicate_id_count = session.query(func.count(OneTimePrekey.prekey_id)).filter(
            OneTimePrekey.device_id == device.id,
            OneTimePrekey.prekey_id == duplicate_prekey["id"],
        ).scalar()
        duplicate_key_count = session.query(func.count(OneTimePrekey.prekey_id)).filter(
            OneTimePrekey.device_id == device.id,
            OneTimePrekey.public_key == duplicate_prekey["public_key"],
        ).scalar()
        assert duplicate_id_count == 1
        assert duplicate_key_count == 1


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


def test_registration_rate_limit_resets_after_window_elapses(client, monkeypatch):
    now = {"value": float(FIXED_TIMESTAMP)}
    attempts = cfg.auth.register_rate_limit_attempts

    monkeypatch.setattr(register_rate_limiter, "_now", lambda: now["value"])

    for index in range(attempts):
        response = _register(
            client,
            username=f"rate_reset_user_{index}",
            password="Password1!",
        )
        assert response.status_code == 201

    blocked = _register(
        client,
        username=f"rate_reset_user_{attempts}",
        password="Password1!",
    )
    assert blocked.status_code == 429
    assert blocked.json() == {"detail": "Too many attempts"}

    now["value"] += cfg.auth.register_rate_limit_window_seconds + 1

    recovered = _register(
        client,
        username=f"rate_reset_user_{attempts + 1}",
        password="Password1!",
    )
    assert recovered.status_code == 201
