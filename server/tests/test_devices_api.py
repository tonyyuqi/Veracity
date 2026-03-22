from datetime import datetime, timedelta, timezone

import pytest

from conftest import (
    FIXED_TIMESTAMP,
    deterministic_uuid,
    format_canonical_utc,
    make_one_time_prekey_payload,
    make_one_time_prekey_upload_payload,
    make_prekey_bundle_registration_payload,
    make_signed_prekey_replacement_payload,
    otp_from_uri,
    sign_bundle,
)
from database import get_session
from models import Device, OneTimePrekey, SignedPreKey, User
from schemas.devices import PrekeyBundleRegistrationRequest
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


def _tamper_base64(value: str) -> str:
    replacement = "A" if value[0] != "A" else "B"
    return f"{replacement}{value[1:]}"


def test_device_routes_reject_missing_or_malformed_bearer_header(client):
    registration_payload, identity = make_prekey_bundle_registration_payload(1, username="alice")
    replacement_payload = make_signed_prekey_replacement_payload(20, username="alice", identity=identity)
    upload_payload = make_one_time_prekey_upload_payload(40)

    for method, path, json_payload in (
        (client.post, "/devices/prekey-bundles", registration_payload),
        (client.put, "/devices/prekey-bundles/signed-prekey", replacement_payload),
        (client.post, "/devices/prekey-bundles/one-time-prekeys", upload_payload),
        (client.post, "/users/alice/prekey-bundle", None),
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


def test_register_prekey_bundle_creates_active_device_and_initial_keys(client):
    register_data, login_data = _register_and_login(client)
    payload, _identity = make_prekey_bundle_registration_payload(1, username="alice")

    response = client.post(
        "/devices/prekey-bundles",
        json=payload,
        headers=_auth_headers(login_data["access_token"]),
    )

    assert response.status_code == 201
    device_id = response.json()["device_id"]

    with get_session() as session:
        device = session.query(Device).filter_by(id=device_id).one()
        user = session.query(User).filter_by(id=register_data["user_id"]).one()
        assert device.user_id == register_data["user_id"]
        assert user.active_device_id == device.id
        assert device.ik_pub_sig == payload["identity_signing_key"]
        assert device.ik_pub_dh == payload["identity_dh_key"]

        signed_prekeys = session.query(SignedPreKey).filter_by(device_id=device_id).all()
        assert len(signed_prekeys) == 1
        assert signed_prekeys[0].is_current is True
        assert signed_prekeys[0].prekey_id == payload["signed_prekey"]["id"]
        assert signed_prekeys[0].public_key == payload["signed_prekey"]["public_key"]
        assert signed_prekeys[0].bundle_signature == payload["bundle_signature"]
        assert format_canonical_utc(signed_prekeys[0].expires_at) == payload["signed_prekey"]["expires_at"]

        onetime_prekeys = session.query(OneTimePrekey).filter_by(device_id=device_id).all()
        assert len(onetime_prekeys) == len(payload["one_time_prekeys"])
        assert {prekey.prekey_id for prekey in onetime_prekeys} == {
            item["id"] for item in payload["one_time_prekeys"]
        }
        assert {prekey.public_key for prekey in onetime_prekeys} == {
            item["public_key"] for item in payload["one_time_prekeys"]
        }

    session_response = client.get("/auth/session", headers=_auth_headers(login_data["access_token"]))
    assert session_response.status_code == 200
    assert session_response.json()["device_id"] == device_id


def test_register_prekey_bundle_rejects_invalid_bundle_signature(client):
    _, login_data = _register_and_login(client)
    payload, _identity = make_prekey_bundle_registration_payload(1, username="alice")
    payload["bundle_signature"] = _tamper_base64(payload["bundle_signature"])

    response = client.post(
        "/devices/prekey-bundles",
        json=payload,
        headers=_auth_headers(login_data["access_token"]),
    )

    assert response.status_code == 422
    assert response.json() == {"detail": "Invalid bundle signature"}


def test_register_prekey_bundle_rejects_expired_signed_prekey(client):
    _, login_data = _register_and_login(client)
    payload, _identity = make_prekey_bundle_registration_payload(
        1,
        username="alice",
        signed_prekey_expires_at=datetime(2020, 1, 1, tzinfo=timezone.utc),
    )

    response = client.post(
        "/devices/prekey-bundles",
        json=payload,
        headers=_auth_headers(login_data["access_token"]),
    )

    assert response.status_code == 422
    assert response.json() == {"detail": "Signed prekey must expire in the future"}


@pytest.mark.parametrize(
    "invalid_id",
    [
        "not-a-uuid",
        deterministic_uuid("spk:upper").upper(),
        deterministic_uuid("spk:nohyphen").replace("-", ""),
    ],
)
def test_register_prekey_bundle_rejects_invalid_signed_prekey_uuid(client, invalid_id: str):
    _, login_data = _register_and_login(client)
    payload, _identity = make_prekey_bundle_registration_payload(1, username="alice")
    payload["signed_prekey"]["id"] = invalid_id
    payload["bundle_signature"] = sign_bundle(
        signing_private_key=_identity["signing_private_key"],
        username="alice",
        identity_dh_key=_identity["identity_dh_key"],
        signed_prekey=payload["signed_prekey"],
    )

    response = client.post(
        "/devices/prekey-bundles",
        json=payload,
        headers=_auth_headers(login_data["access_token"]),
    )

    assert response.status_code == 422


@pytest.mark.parametrize(
    "invalid_id",
    [
        "not-a-uuid",
        deterministic_uuid("opk:upper").upper(),
        deterministic_uuid("opk:nohyphen").replace("-", ""),
    ],
)
def test_register_prekey_bundle_rejects_invalid_one_time_prekey_uuid(client, invalid_id: str):
    _, login_data = _register_and_login(client)
    payload, _identity = make_prekey_bundle_registration_payload(1, username="alice")
    payload["one_time_prekeys"][0]["id"] = invalid_id

    response = client.post(
        "/devices/prekey-bundles",
        json=payload,
        headers=_auth_headers(login_data["access_token"]),
    )

    assert response.status_code == 422


def test_register_prekey_bundle_rejects_too_many_one_time_prekeys(client):
    _, login_data = _register_and_login(client)
    payload, _identity = make_prekey_bundle_registration_payload(1, username="alice", opk_count=101)

    response = client.post(
        "/devices/prekey-bundles",
        json=payload,
        headers=_auth_headers(login_data["access_token"]),
    )

    assert response.status_code == 422


def test_register_prekey_bundle_allows_same_prekey_ids_across_devices(client):
    _, alice_login = _register_and_login(client, username="alice")
    _, bob_login = _register_and_login(client, username="bob")
    alice_headers = _auth_headers(alice_login["access_token"])
    bob_headers = _auth_headers(bob_login["access_token"])
    alice_payload, _alice_identity = make_prekey_bundle_registration_payload(1, username="alice", opk_count=2)
    bob_payload, bob_identity = make_prekey_bundle_registration_payload(20, username="bob", opk_count=2)

    bob_payload["signed_prekey"]["id"] = alice_payload["signed_prekey"]["id"]
    for bob_opk, alice_opk in zip(bob_payload["one_time_prekeys"], alice_payload["one_time_prekeys"], strict=True):
        bob_opk["id"] = alice_opk["id"]
    bob_payload["bundle_signature"] = sign_bundle(
        signing_private_key=bob_identity["signing_private_key"],
        username="bob",
        identity_dh_key=bob_identity["identity_dh_key"],
        signed_prekey=bob_payload["signed_prekey"],
    )

    alice_response = client.post("/devices/prekey-bundles", json=alice_payload, headers=alice_headers)
    bob_response = client.post("/devices/prekey-bundles", json=bob_payload, headers=bob_headers)

    assert alice_response.status_code == 201
    assert bob_response.status_code == 201


def test_register_prekey_bundle_deactivates_previous_active_device(client):
    register_data, login_data = _register_and_login(client)
    first_payload, _first_identity = make_prekey_bundle_registration_payload(1, username="alice")
    second_payload, _second_identity = make_prekey_bundle_registration_payload(20, username="alice")
    headers = _auth_headers(login_data["access_token"])

    first_response = client.post("/devices/prekey-bundles", json=first_payload, headers=headers)
    second_response = client.post("/devices/prekey-bundles", json=second_payload, headers=headers)

    assert first_response.status_code == 201
    assert second_response.status_code == 201

    with get_session() as session:
        user = session.query(User).filter_by(id=register_data["user_id"]).one()
        devices = session.query(Device).filter_by(user_id=register_data["user_id"]).all()
        assert len(devices) == 2
        assert user.active_device_id == second_response.json()["device_id"]
        active_device = session.query(Device).filter_by(id=user.active_device_id).one()
        assert active_device.ik_pub_sig == second_payload["identity_signing_key"]


def test_register_prekey_bundle_rolls_back_on_failure(test_db, client, monkeypatch: pytest.MonkeyPatch):
    register_data, _ = _register_and_login(client)
    payload, _identity = make_prekey_bundle_registration_payload(1, username="alice")

    def fail_store_one_time_prekeys(session, device_id: str, one_time_prekeys) -> None:
        raise RuntimeError("boom")

    monkeypatch.setattr(devices_service, "_store_one_time_prekeys", fail_store_one_time_prekeys)

    with pytest.raises(RuntimeError, match="boom"):
        devices_service.register_prekey_bundle(
            user_id=register_data["user_id"],
            username="alice",
            session_id="missing-session",
            req=PrekeyBundleRegistrationRequest(**payload),
        )

    with get_session() as session:
        user = session.query(User).filter_by(id=register_data["user_id"]).one()
        assert user.active_device_id is None
        devices = session.query(Device).filter_by(user_id=register_data["user_id"]).all()
        assert devices == []
        assert session.query(SignedPreKey).count() == 0
        assert session.query(OneTimePrekey).count() == 0


def test_replace_signed_prekey_retires_current_and_cleans_expired_entries(
    client,
    monkeypatch: pytest.MonkeyPatch,
):
    register_data, login_data = _register_and_login(client)
    headers = _auth_headers(login_data["access_token"])
    signed_prekey_expires_at = datetime(2031, 1, 1, tzinfo=timezone.utc)
    initial_payload, identity = make_prekey_bundle_registration_payload(
        1,
        username="alice",
        signed_prekey_expires_at=signed_prekey_expires_at,
    )
    replacement_payload = make_signed_prekey_replacement_payload(
        50,
        username="alice",
        identity=identity,
        signed_prekey_expires_at=signed_prekey_expires_at,
    )
    now = datetime.now(timezone.utc).replace(microsecond=0) + timedelta(minutes=5)

    monkeypatch.setattr(devices_service, "_now_utc", lambda: now)

    register_response = client.post("/devices/prekey-bundles", json=initial_payload, headers=headers)
    assert register_response.status_code == 201

    expired_payload = make_signed_prekey_replacement_payload(
        70,
        username="alice",
        identity=identity,
        signed_prekey_expires_at=signed_prekey_expires_at,
    )
    recent_payload = make_signed_prekey_replacement_payload(
        90,
        username="alice",
        identity=identity,
        signed_prekey_expires_at=signed_prekey_expires_at,
    )
    with get_session() as session:
        user = session.query(User).filter_by(id=register_data["user_id"]).one()
        device = session.query(Device).filter_by(id=user.active_device_id).one()
        session.add_all(
            [
                SignedPreKey(
                    device_id=device.id,
                    prekey_id=expired_payload["signed_prekey"]["id"],
                    public_key=expired_payload["signed_prekey"]["public_key"],
                    bundle_signature=expired_payload["bundle_signature"],
                    expires_at=datetime(2031, 1, 1, tzinfo=timezone.utc),
                    is_current=False,
                    replaced_at=now - devices_service.SIGNED_PREKEY_RETENTION - timedelta(seconds=1),
                ),
                SignedPreKey(
                    device_id=device.id,
                    prekey_id=recent_payload["signed_prekey"]["id"],
                    public_key=recent_payload["signed_prekey"]["public_key"],
                    bundle_signature=recent_payload["bundle_signature"],
                    expires_at=datetime(2031, 1, 2, tzinfo=timezone.utc),
                    is_current=False,
                    replaced_at=now - devices_service.SIGNED_PREKEY_RETENTION + timedelta(seconds=1),
                ),
            ]
        )

    response = client.put(
        "/devices/prekey-bundles/signed-prekey",
        json=replacement_payload,
        headers=headers,
    )

    assert response.status_code == 204
    assert response.content == b""

    with get_session() as session:
        user = session.query(User).filter_by(id=register_data["user_id"]).one()
        device = session.query(Device).filter_by(id=user.active_device_id).one()
        signed_prekeys = session.query(SignedPreKey).filter_by(device_id=device.id).all()
        current_prekeys = [prekey for prekey in signed_prekeys if prekey.is_current]
        assert len(current_prekeys) == 1
        assert current_prekeys[0].prekey_id == replacement_payload["signed_prekey"]["id"]
        assert current_prekeys[0].public_key == replacement_payload["signed_prekey"]["public_key"]
        assert current_prekeys[0].bundle_signature == replacement_payload["bundle_signature"]
        assert all(prekey.prekey_id != expired_payload["signed_prekey"]["id"] for prekey in signed_prekeys)
        assert any(prekey.prekey_id == recent_payload["signed_prekey"]["id"] for prekey in signed_prekeys)

        retired_original = next(
            prekey for prekey in signed_prekeys if prekey.prekey_id == initial_payload["signed_prekey"]["id"]
        )
        assert retired_original.is_current is False
        assert format_canonical_utc(retired_original.replaced_at) == format_canonical_utc(now)


def test_replace_signed_prekey_requires_active_device(client):
    _, login_data = _register_and_login(client)
    _registration_payload, identity = make_prekey_bundle_registration_payload(1, username="alice")

    response = client.put(
        "/devices/prekey-bundles/signed-prekey",
        json=make_signed_prekey_replacement_payload(20, username="alice", identity=identity),
        headers=_auth_headers(login_data["access_token"]),
    )

    assert response.status_code == 409
    assert response.json() == {"detail": "Active device session required"}


def test_replace_signed_prekey_rejects_invalid_bundle_signature(client):
    _, login_data = _register_and_login(client)
    registration_payload, identity = make_prekey_bundle_registration_payload(1, username="alice")
    headers = _auth_headers(login_data["access_token"])

    register_response = client.post("/devices/prekey-bundles", json=registration_payload, headers=headers)
    assert register_response.status_code == 201

    replacement_payload = make_signed_prekey_replacement_payload(20, username="alice", identity=identity)
    replacement_payload["bundle_signature"] = _tamper_base64(replacement_payload["bundle_signature"])

    response = client.put(
        "/devices/prekey-bundles/signed-prekey",
        json=replacement_payload,
        headers=headers,
    )

    assert response.status_code == 422
    assert response.json() == {"detail": "Invalid bundle signature"}


def test_replace_signed_prekey_rejects_duplicate_prekey_id_within_device(client):
    _, login_data = _register_and_login(client)
    registration_payload, identity = make_prekey_bundle_registration_payload(1, username="alice")
    headers = _auth_headers(login_data["access_token"])

    register_response = client.post("/devices/prekey-bundles", json=registration_payload, headers=headers)
    assert register_response.status_code == 201

    replacement_payload = make_signed_prekey_replacement_payload(20, username="alice", identity=identity)
    replacement_payload["signed_prekey"]["id"] = registration_payload["signed_prekey"]["id"]
    replacement_payload["bundle_signature"] = sign_bundle(
        signing_private_key=identity["signing_private_key"],
        username="alice",
        identity_dh_key=identity["identity_dh_key"],
        signed_prekey=replacement_payload["signed_prekey"],
    )

    response = client.put(
        "/devices/prekey-bundles/signed-prekey",
        json=replacement_payload,
        headers=headers,
    )

    assert response.status_code == 409
    assert response.json() == {"detail": "Resource conflict"}


def test_upload_one_time_prekeys_rejects_empty_and_duplicate_batches(client):
    _, login_data = _register_and_login(client)
    headers = _auth_headers(login_data["access_token"])
    registration_payload, _identity = make_prekey_bundle_registration_payload(1, username="alice")

    register_response = client.post("/devices/prekey-bundles", json=registration_payload, headers=headers)
    assert register_response.status_code == 201

    empty_response = client.post(
        "/devices/prekey-bundles/one-time-prekeys",
        json={"one_time_prekeys": []},
        headers=headers,
    )
    duplicate_id = deterministic_uuid("opk:duplicate")
    duplicate_public_key = make_one_time_prekey_payload(30, prekey_id=duplicate_id)["public_key"]
    duplicate_response = client.post(
        "/devices/prekey-bundles/one-time-prekeys",
        json={
            "one_time_prekeys": [
                {"id": duplicate_id, "public_key": duplicate_public_key},
                {
                    "id": duplicate_id,
                    "public_key": make_one_time_prekey_payload(
                        31,
                        prekey_id=deterministic_uuid("opk:other"),
                    )["public_key"],
                },
            ]
        },
        headers=headers,
    )
    duplicate_public_key_response = client.post(
        "/devices/prekey-bundles/one-time-prekeys",
        json={
            "one_time_prekeys": [
                {"id": deterministic_uuid("opk:a"), "public_key": duplicate_public_key},
                {"id": deterministic_uuid("opk:b"), "public_key": duplicate_public_key},
            ]
        },
        headers=headers,
    )

    assert empty_response.status_code == 422
    assert duplicate_response.status_code == 422
    assert duplicate_public_key_response.status_code == 422


def test_upload_one_time_prekeys_rejects_too_many_prekeys(client):
    _, login_data = _register_and_login(client)
    headers = _auth_headers(login_data["access_token"])
    registration_payload, _identity = make_prekey_bundle_registration_payload(1, username="alice")

    register_response = client.post("/devices/prekey-bundles", json=registration_payload, headers=headers)
    assert register_response.status_code == 201

    response = client.post(
        "/devices/prekey-bundles/one-time-prekeys",
        json=make_one_time_prekey_upload_payload(40, count=101),
        headers=headers,
    )

    assert response.status_code == 422


def test_upload_one_time_prekeys_stores_new_keys(client):
    register_data, login_data = _register_and_login(client)
    headers = _auth_headers(login_data["access_token"])
    registration_payload, _identity = make_prekey_bundle_registration_payload(1, username="alice")

    register_response = client.post("/devices/prekey-bundles", json=registration_payload, headers=headers)
    assert register_response.status_code == 201

    upload_payload = make_one_time_prekey_upload_payload(40, count=2)
    response = client.post(
        "/devices/prekey-bundles/one-time-prekeys",
        json=upload_payload,
        headers=headers,
    )

    assert response.status_code == 201
    assert response.json() == {"uploaded": 2}

    with get_session() as session:
        user = session.query(User).filter_by(id=register_data["user_id"]).one()
        device = session.query(Device).filter_by(id=user.active_device_id).one()
        onetime_prekeys = session.query(OneTimePrekey).filter_by(device_id=device.id).all()
        assert len(onetime_prekeys) == 5


def test_upload_one_time_prekeys_requires_active_device(client):
    _, login_data = _register_and_login(client)

    response = client.post(
        "/devices/prekey-bundles/one-time-prekeys",
        json=make_one_time_prekey_upload_payload(10, count=2),
        headers=_auth_headers(login_data["access_token"]),
    )

    assert response.status_code == 409
    assert response.json() == {"detail": "Active device session required"}


def test_register_prekey_bundle_revokes_other_user_sessions(client):
    register_data, first_login = _register_and_login(client)
    valid_otp = otp_from_uri(register_data["otp_uri"], at_time=FIXED_TIMESTAMP)
    second_login = _login(client, "alice", "Password1!", valid_otp)
    assert second_login.status_code == 200
    second_login_data = second_login.json()

    payload, _identity = make_prekey_bundle_registration_payload(1, username="alice")
    response = client.post(
        "/devices/prekey-bundles",
        json=payload,
        headers=_auth_headers(second_login_data["access_token"]),
    )

    assert response.status_code == 201

    revoked = client.get("/auth/session", headers=_auth_headers(first_login["access_token"]))
    active = client.get("/auth/session", headers=_auth_headers(second_login_data["access_token"]))
    assert revoked.status_code == 401
    assert active.status_code == 200
    assert active.json()["device_id"] == response.json()["device_id"]


def test_claim_prekey_bundle_returns_bundle_and_consumes_oldest_opk(client):
    _, alice_login = _register_and_login(client, username="alice")
    bob_register, bob_login = _register_and_login(client, username="bob")
    bob_headers = _auth_headers(bob_login["access_token"])
    alice_headers = _auth_headers(alice_login["access_token"])
    alice_payload, _alice_identity = make_prekey_bundle_registration_payload(100, username="alice", opk_count=1)
    bob_payload, _identity = make_prekey_bundle_registration_payload(1, username="bob", opk_count=2)

    alice_register_response = client.post("/devices/prekey-bundles", json=alice_payload, headers=alice_headers)
    register_response = client.post("/devices/prekey-bundles", json=bob_payload, headers=bob_headers)
    assert alice_register_response.status_code == 201
    assert register_response.status_code == 201

    with get_session() as session:
        bob_user = session.query(User).filter_by(id=bob_register["user_id"]).one()
        bob_device = session.query(Device).filter_by(id=bob_user.active_device_id).one()
        bob_spk = session.query(SignedPreKey).filter_by(device_id=bob_device.id, is_current=True).one()
        opks = (
            session.query(OneTimePrekey)
            .filter_by(device_id=bob_device.id)
            .order_by(OneTimePrekey.created_at.asc(), OneTimePrekey.prekey_id.asc())
            .all()
        )
        bob_device_id = bob_device.id
        bob_spk_id = bob_spk.prekey_id
        expected_ids = [prekey.prekey_id for prekey in opks]
        expected_pubs = [prekey.public_key for prekey in opks]

    first_claim = client.post("/users/bob/prekey-bundle", headers=alice_headers)
    second_claim = client.post("/users/bob/prekey-bundle", headers=alice_headers)
    third_claim = client.post("/users/bob/prekey-bundle", headers=alice_headers)

    assert first_claim.status_code == 200
    assert first_claim.json() == {
        "username": "bob",
        "device_id": bob_device_id,
        "identity_signing_key": bob_payload["identity_signing_key"],
        "identity_dh_key": bob_payload["identity_dh_key"],
        "signed_prekey": {
            "id": bob_spk_id,
            "public_key": bob_payload["signed_prekey"]["public_key"],
            "expires_at": bob_payload["signed_prekey"]["expires_at"],
        },
        "bundle_signature": bob_payload["bundle_signature"],
        "one_time_prekey": {
            "id": expected_ids[0],
            "public_key": expected_pubs[0],
        },
    }
    assert second_claim.status_code == 200
    assert second_claim.json()["one_time_prekey"] == {
        "id": expected_ids[1],
        "public_key": expected_pubs[1],
    }
    assert third_claim.status_code == 200
    assert third_claim.json()["one_time_prekey"] is None

    with get_session() as session:
        remaining = session.query(OneTimePrekey).filter_by(device_id=bob_device_id).count()
        assert remaining == 0


def test_claim_prekey_bundle_returns_404_when_bundle_is_unavailable(client):
    _, alice_login = _register_and_login(client, username="alice")
    alice_headers = _auth_headers(alice_login["access_token"])
    alice_payload, _alice_identity = make_prekey_bundle_registration_payload(100, username="alice", opk_count=1)

    alice_register = client.post("/devices/prekey-bundles", json=alice_payload, headers=alice_headers)
    assert alice_register.status_code == 201

    missing_user = client.post("/users/missing/prekey-bundle", headers=alice_headers)
    assert missing_user.status_code == 404
    assert missing_user.json() == {"detail": "Key bundle not found"}

    _register(client, username="bob")
    no_device = client.post("/users/bob/prekey-bundle", headers=alice_headers)
    assert no_device.status_code == 404
    assert no_device.json() == {"detail": "Key bundle not found"}

    carol_register, carol_login = _register_and_login(client, username="carol")
    payload, _identity = make_prekey_bundle_registration_payload(1, username="carol")
    register_response = client.post(
        "/devices/prekey-bundles",
        json=payload,
        headers=_auth_headers(carol_login["access_token"]),
    )
    assert register_response.status_code == 201

    with get_session() as session:
        carol_user = session.query(User).filter_by(id=carol_register["user_id"]).one()
        device = session.query(Device).filter_by(id=carol_user.active_device_id).one()
        session.query(SignedPreKey).filter_by(device_id=device.id, is_current=True).update(
            {SignedPreKey.is_current: False},
            synchronize_session=False,
        )

    no_current_spk = client.post("/users/carol/prekey-bundle", headers=alice_headers)
    assert no_current_spk.status_code == 404
    assert no_current_spk.json() == {"detail": "Key bundle not found"}


def test_claim_prekey_bundle_returns_404_for_expired_current_signed_prekey(client):
    _, alice_login = _register_and_login(client, username="alice")
    _, bob_login = _register_and_login(client, username="bob")
    bob_headers = _auth_headers(bob_login["access_token"])
    alice_headers = _auth_headers(alice_login["access_token"])
    alice_payload, _alice_identity = make_prekey_bundle_registration_payload(100, username="alice", opk_count=1)
    payload, _identity = make_prekey_bundle_registration_payload(
        1,
        username="bob",
        signed_prekey_expires_at=datetime(2030, 1, 1, tzinfo=timezone.utc),
    )

    alice_register_response = client.post("/devices/prekey-bundles", json=alice_payload, headers=alice_headers)
    register_response = client.post("/devices/prekey-bundles", json=payload, headers=bob_headers)
    assert alice_register_response.status_code == 201
    assert register_response.status_code == 201

    with get_session() as session:
        bob_user = session.query(User).filter_by(username="bob").one()
        device = session.query(Device).filter_by(id=bob_user.active_device_id).one()
        signed_prekey = session.query(SignedPreKey).filter_by(device_id=device.id, is_current=True).one()
        signed_prekey.expires_at = datetime(2020, 1, 1, tzinfo=timezone.utc)

    claim = client.post("/users/bob/prekey-bundle", headers=alice_headers)
    assert claim.status_code == 404
    assert claim.json() == {"detail": "Key bundle not found"}


def test_claim_prekey_bundle_requires_active_device_session(client):
    _, alice_login = _register_and_login(client, username="alice")
    _, bob_login = _register_and_login(client, username="bob")
    bob_headers = _auth_headers(bob_login["access_token"])
    bob_payload, _identity = make_prekey_bundle_registration_payload(1, username="bob", opk_count=1)

    register_response = client.post("/devices/prekey-bundles", json=bob_payload, headers=bob_headers)
    assert register_response.status_code == 201

    claim = client.post("/users/bob/prekey-bundle", headers=_auth_headers(alice_login["access_token"]))
    assert claim.status_code == 409
    assert claim.json() == {"detail": "Active device session required"}
