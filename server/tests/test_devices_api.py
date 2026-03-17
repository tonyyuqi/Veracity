import base64
from datetime import datetime, timedelta, timezone

import pytest

from conftest import FIXED_TIMESTAMP, otp_from_uri
from database import get_session
from models import Device, OneTimePrekey, SignedPreKey
from schemas.devices import DeviceRegistrationRequest
from services import devices as devices_service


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


def _register_and_login(client, username="alice", password="Password1!"):
    register_data = _register(client, username=username, password=password)
    otp = otp_from_uri(register_data["otp_uri"], at_time=FIXED_TIMESTAMP)
    response = _login(client, username, password, otp)
    assert response.status_code == 200
    return register_data, response.json()


def _auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _b64_bytes(seed: int, length: int) -> str:
    return base64.b64encode(bytes([seed]) * length).decode()


def _device_payload(seed: int, opk_count: int = 3) -> dict[str, object]:
    return {
        "ik_pub": _b64_bytes(seed, 32),
        "spk_pub": _b64_bytes(seed + 1, 32),
        "spk_sig": _b64_bytes(seed + 2, 64),
        "opk_pubs": [_b64_bytes(seed + 3 + index, 32) for index in range(opk_count)],
    }


def _rotate_payload(seed: int) -> dict[str, str]:
    return {
        "spk_pub": _b64_bytes(seed, 32),
        "spk_sig": _b64_bytes(seed + 1, 64),
    }


def _upload_payload(seed: int, count: int = 2) -> dict[str, list[str]]:
    return {
        "opk_pubs": [_b64_bytes(seed + index, 32) for index in range(count)],
    }


def _utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def test_device_routes_reject_missing_or_malformed_bearer_header(client):
    payload = _device_payload(1)
    rotate_payload = _rotate_payload(20)
    upload_payload = _upload_payload(40)

    for method, path, json_payload in (
        (client.post, "/devices", payload),
        (client.put, "/devices/signed-prekey", rotate_payload),
        (client.post, "/devices/onetime-prekeys", upload_payload),
        (client.post, "/users/alice/key-bundle", None),
    ):
        if json_payload is None:
            missing_header = method(path)
            malformed_header = method(
                path,
                headers={"Authorization": "Token not-a-bearer-token"},
            )
        else:
            missing_header = method(path, json=json_payload)
            malformed_header = method(
                path,
                json=json_payload,
                headers={"Authorization": "Token not-a-bearer-token"},
            )

        assert missing_header.status_code == 401
        assert missing_header.json() == {"detail": "Unauthorized"}
        assert malformed_header.status_code == 401
        assert malformed_header.json() == {"detail": "Unauthorized"}


def test_register_device_creates_active_device_and_initial_keys(client):
    register_data, login_data = _register_and_login(client)
    payload = _device_payload(1)

    response = client.post(
        "/devices",
        json=payload,
        headers=_auth_headers(login_data["access_token"]),
    )

    assert response.status_code == 201
    device_id = response.json()["device_id"]

    with get_session() as session:
        device = session.query(Device).filter_by(id=device_id).one()
        assert device.user_id == register_data["user_id"]
        assert device.is_active is True
        assert device.ik_pub == payload["ik_pub"]

        signed_prekeys = session.query(SignedPreKey).filter_by(device_id=device_id).all()
        assert len(signed_prekeys) == 1
        assert signed_prekeys[0].is_current is True
        assert signed_prekeys[0].public_key == payload["spk_pub"]
        assert signed_prekeys[0].signature == payload["spk_sig"]

        onetime_prekeys = session.query(OneTimePrekey).filter_by(device_id=device_id).all()
        assert len(onetime_prekeys) == len(payload["opk_pubs"])
        assert {prekey.public_key for prekey in onetime_prekeys} == set(payload["opk_pubs"])


def test_register_device_deactivates_previous_active_device(client):
    register_data, login_data = _register_and_login(client)
    first_payload = _device_payload(1)
    second_payload = _device_payload(20)
    headers = _auth_headers(login_data["access_token"])

    first_response = client.post("/devices", json=first_payload, headers=headers)
    second_response = client.post("/devices", json=second_payload, headers=headers)

    assert first_response.status_code == 201
    assert second_response.status_code == 201

    with get_session() as session:
        devices = session.query(Device).filter_by(user_id=register_data["user_id"]).all()
        active_devices = [device for device in devices if device.is_active]
        assert len(devices) == 2
        assert len(active_devices) == 1
        assert active_devices[0].id == second_response.json()["device_id"]
        assert active_devices[0].ik_pub == second_payload["ik_pub"]


def test_register_device_rolls_back_on_failure(test_db, client, monkeypatch: pytest.MonkeyPatch):
    register_data, _ = _register_and_login(client)
    payload = _device_payload(1)

    def fail_store_onetime_prekeys(session, device_id: str, opk_pubs: list[str]) -> None:
        raise RuntimeError("boom")

    monkeypatch.setattr(devices_service, "_store_onetime_prekeys", fail_store_onetime_prekeys)

    with pytest.raises(RuntimeError, match="boom"):
        devices_service.register_device(
            register_data["user_id"],
            DeviceRegistrationRequest(**payload),
        )

    with get_session() as session:
        devices = session.query(Device).filter_by(user_id=register_data["user_id"]).all()
        assert devices == []
        assert session.query(SignedPreKey).count() == 0
        assert session.query(OneTimePrekey).count() == 0


def test_rotate_signed_prekey_retires_current_and_cleans_expired_entries(
    client,
    monkeypatch: pytest.MonkeyPatch,
):
    register_data, login_data = _register_and_login(client)
    headers = _auth_headers(login_data["access_token"])
    initial_payload = _device_payload(1)
    rotation_payload = _rotate_payload(50)
    now = datetime(2030, 1, 1, tzinfo=timezone.utc)

    monkeypatch.setattr(devices_service, "_now_utc", lambda: now)

    register_response = client.post("/devices", json=initial_payload, headers=headers)
    assert register_response.status_code == 201

    expired_payload = _rotate_payload(70)
    recent_payload = _rotate_payload(90)
    with get_session() as session:
        device = session.query(Device).filter_by(user_id=register_data["user_id"], is_active=True).one()
        session.add_all(
            [
                SignedPreKey(
                    device_id=device.id,
                    public_key=expired_payload["spk_pub"],
                    signature=expired_payload["spk_sig"],
                    is_current=False,
                    replaced_at=now - devices_service.SIGNED_PREKEY_RETENTION - timedelta(seconds=1),
                ),
                SignedPreKey(
                    device_id=device.id,
                    public_key=recent_payload["spk_pub"],
                    signature=recent_payload["spk_sig"],
                    is_current=False,
                    replaced_at=now - devices_service.SIGNED_PREKEY_RETENTION + timedelta(seconds=1),
                ),
            ]
        )

    response = client.put("/devices/signed-prekey", json=rotation_payload, headers=headers)

    assert response.status_code == 204
    assert response.content == b""

    with get_session() as session:
        device = session.query(Device).filter_by(user_id=register_data["user_id"], is_active=True).one()
        signed_prekeys = session.query(SignedPreKey).filter_by(device_id=device.id).all()
        current_prekeys = [prekey for prekey in signed_prekeys if prekey.is_current]
        assert len(current_prekeys) == 1
        assert current_prekeys[0].public_key == rotation_payload["spk_pub"]
        assert current_prekeys[0].signature == rotation_payload["spk_sig"]
        assert all(prekey.public_key != expired_payload["spk_pub"] for prekey in signed_prekeys)
        assert any(prekey.public_key == recent_payload["spk_pub"] for prekey in signed_prekeys)

        retired_original = next(
            prekey for prekey in signed_prekeys if prekey.public_key == initial_payload["spk_pub"]
        )
        assert retired_original.is_current is False
        assert _utc(retired_original.replaced_at) == now


def test_rotate_signed_prekey_requires_active_device(client):
    _, login_data = _register_and_login(client)

    response = client.put(
        "/devices/signed-prekey",
        json=_rotate_payload(1),
        headers=_auth_headers(login_data["access_token"]),
    )

    assert response.status_code == 409
    assert response.json() == {"detail": "Active device required"}


def test_upload_onetime_prekeys_rejects_empty_and_duplicate_batches(client):
    _, login_data = _register_and_login(client)
    headers = _auth_headers(login_data["access_token"])

    register_response = client.post("/devices", json=_device_payload(1), headers=headers)
    assert register_response.status_code == 201

    empty_response = client.post(
        "/devices/onetime-prekeys",
        json={"opk_pubs": []},
        headers=headers,
    )
    duplicate_value = _b64_bytes(30, 32)
    duplicate_response = client.post(
        "/devices/onetime-prekeys",
        json={"opk_pubs": [duplicate_value, duplicate_value]},
        headers=headers,
    )

    assert empty_response.status_code == 422
    assert duplicate_response.status_code == 422


def test_upload_onetime_prekeys_stores_new_keys(client):
    register_data, login_data = _register_and_login(client)
    headers = _auth_headers(login_data["access_token"])

    register_response = client.post("/devices", json=_device_payload(1), headers=headers)
    assert register_response.status_code == 201

    response = client.post(
        "/devices/onetime-prekeys",
        json=_upload_payload(40, count=2),
        headers=headers,
    )

    assert response.status_code == 201
    assert response.json() == {"uploaded": 2}

    with get_session() as session:
        device = session.query(Device).filter_by(user_id=register_data["user_id"], is_active=True).one()
        onetime_prekeys = session.query(OneTimePrekey).filter_by(device_id=device.id).all()
        assert len(onetime_prekeys) == 5


def test_upload_onetime_prekeys_requires_active_device(client):
    _, login_data = _register_and_login(client)

    response = client.post(
        "/devices/onetime-prekeys",
        json=_upload_payload(10, count=2),
        headers=_auth_headers(login_data["access_token"]),
    )

    assert response.status_code == 409
    assert response.json() == {"detail": "Active device required"}


def test_claim_key_bundle_returns_bundle_and_consumes_oldest_opk(client):
    _, alice_login = _register_and_login(client, username="alice")
    bob_register, bob_login = _register_and_login(client, username="bob")
    bob_headers = _auth_headers(bob_login["access_token"])
    alice_headers = _auth_headers(alice_login["access_token"])
    bob_payload = _device_payload(1, opk_count=2)

    register_response = client.post("/devices", json=bob_payload, headers=bob_headers)
    assert register_response.status_code == 201

    with get_session() as session:
        bob_device = session.query(Device).filter_by(user_id=bob_register["user_id"], is_active=True).one()
        bob_spk = session.query(SignedPreKey).filter_by(device_id=bob_device.id, is_current=True).one()
        opks = (
            session.query(OneTimePrekey)
            .filter_by(device_id=bob_device.id)
            .order_by(OneTimePrekey.created_at.asc(), OneTimePrekey.id.asc())
            .all()
        )
        bob_device_id = bob_device.id
        bob_spk_id = bob_spk.id
        expected_ids = [prekey.id for prekey in opks]
        expected_pubs = [prekey.public_key for prekey in opks]

    first_claim = client.post("/users/BOB/key-bundle", headers=alice_headers)
    second_claim = client.post("/users/bob/key-bundle", headers=alice_headers)
    third_claim = client.post("/users/bob/key-bundle", headers=alice_headers)

    assert first_claim.status_code == 200
    assert first_claim.json() == {
        "device_id": bob_device_id,
        "ik_pub": bob_payload["ik_pub"],
        "spk_id": bob_spk_id,
        "spk_pub": bob_payload["spk_pub"],
        "spk_sig": bob_payload["spk_sig"],
        "opk_id": expected_ids[0],
        "opk_pub": expected_pubs[0],
    }
    assert second_claim.status_code == 200
    assert second_claim.json()["opk_id"] == expected_ids[1]
    assert second_claim.json()["opk_pub"] == expected_pubs[1]
    assert third_claim.status_code == 200
    assert third_claim.json()["opk_id"] is None
    assert third_claim.json()["opk_pub"] is None

    with get_session() as session:
        remaining = session.query(OneTimePrekey).filter_by(device_id=bob_device_id).count()
        assert remaining == 0


def test_claim_key_bundle_returns_404_when_bundle_is_unavailable(client):
    _, alice_login = _register_and_login(client, username="alice")
    alice_headers = _auth_headers(alice_login["access_token"])

    missing_user = client.post("/users/missing/key-bundle", headers=alice_headers)
    assert missing_user.status_code == 404
    assert missing_user.json() == {"detail": "Key bundle not found"}

    _register(client, username="bob")
    no_device = client.post("/users/bob/key-bundle", headers=alice_headers)
    assert no_device.status_code == 404
    assert no_device.json() == {"detail": "Key bundle not found"}

    carol_register, carol_login = _register_and_login(client, username="carol")
    register_response = client.post(
        "/devices",
        json=_device_payload(1),
        headers=_auth_headers(carol_login["access_token"]),
    )
    assert register_response.status_code == 201

    with get_session() as session:
        device = session.query(Device).filter_by(user_id=carol_register["user_id"], is_active=True).one()
        session.query(SignedPreKey).filter_by(device_id=device.id, is_current=True).update(
            {SignedPreKey.is_current: False},
            synchronize_session=False,
        )

    no_current_spk = client.post("/users/carol/key-bundle", headers=alice_headers)
    assert no_current_spk.status_code == 404
    assert no_current_spk.json() == {"detail": "Key bundle not found"}
