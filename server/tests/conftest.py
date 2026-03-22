import base64
from datetime import datetime, timezone
from pathlib import Path
import sys
from urllib.parse import parse_qs, urlparse
import uuid

SERVER_ROOT = Path(__file__).resolve().parents[1]
if str(SERVER_ROOT) not in sys.path:
    sys.path.insert(0, str(SERVER_ROOT))

import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from cryptography.hazmat.primitives.twofactor.totp import TOTP
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event

import database
from bundle import encode_bundle_sig_msg, encode_session_bind_sig_msg, format_canonical_utc
from config import cfg
from main import app
from services.auth import credentials
from services.auth.rate_limit import login_rate_limiter, register_rate_limiter

FIXED_TIMESTAMP = 1_800_000_000
DEFAULT_SIGNED_PREKEY_EXPIRES_AT = datetime(2030, 1, 1, tzinfo=timezone.utc)


def _totp_code(secret: bytes, at_time: int) -> str:
    return TOTP(
        key=secret,
        length=cfg.auth.totp_digits,
        algorithm=hashes.SHA1(),
        time_step=cfg.auth.totp_period_seconds,
    ).generate(at_time).decode()


def otp_from_uri(otp_uri: str, at_time: int) -> str:
    query = parse_qs(urlparse(otp_uri).query)
    secret_b32 = query["secret"][0]
    secret = base64.b32decode(secret_b32, casefold=True)
    return _totp_code(secret, at_time)


def _raw_bytes(seed: int, length: int = 32) -> bytes:
    return bytes([seed % 256]) * length


def _raw_public_key(public_key) -> bytes:
    return public_key.public_bytes(Encoding.Raw, PublicFormat.Raw)


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def deterministic_uuid(label: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, label))


def seeded_ed25519_private_key(seed: int) -> Ed25519PrivateKey:
    return Ed25519PrivateKey.from_private_bytes(_raw_bytes(seed))


def seeded_ed25519_public_key_b64(seed: int) -> str:
    return _b64(_raw_public_key(seeded_ed25519_private_key(seed).public_key()))


def seeded_x25519_public_key_b64(seed: int) -> str:
    private_key = X25519PrivateKey.from_private_bytes(_raw_bytes(seed))
    return _b64(_raw_public_key(private_key.public_key()))


def make_signed_prekey_payload(
    seed: int,
    prekey_id: str | None = None,
    expires_at: datetime | None = None,
) -> dict[str, str]:
    expiry = expires_at or DEFAULT_SIGNED_PREKEY_EXPIRES_AT
    return {
        "id": prekey_id or deterministic_uuid(f"spk:{seed}"),
        "public_key": seeded_x25519_public_key_b64(seed),
        "expires_at": format_canonical_utc(expiry),
    }


def make_one_time_prekey_payload(seed: int, prekey_id: str | None = None) -> dict[str, str]:
    return {
        "id": prekey_id or deterministic_uuid(f"opk:{seed}"),
        "public_key": seeded_x25519_public_key_b64(seed),
    }


def sign_bundle(
    signing_private_key: Ed25519PrivateKey,
    username: str,
    identity_dh_key: str,
    signed_prekey: dict[str, str],
) -> str:
    expires_at = datetime.strptime(signed_prekey["expires_at"], "%Y-%m-%dT%H:%M:%SZ").replace(
        tzinfo=timezone.utc
    )
    message = encode_bundle_sig_msg(
        username=username,
        ik_pub_dh=identity_dh_key,
        spk_id=signed_prekey["id"],
        spk_pub=signed_prekey["public_key"],
        spk_exp=expires_at,
    )
    return _b64(signing_private_key.sign(message))


def sign_session_bind(
    signing_private_key: Ed25519PrivateKey,
    session_id: str,
    username: str,
    device_id: str,
) -> str:
    message = encode_session_bind_sig_msg(
        session_id=session_id,
        username=username,
        device_id=device_id,
    )
    return _b64(signing_private_key.sign(message))


def make_identity_material(seed: int) -> dict[str, object]:
    signing_private_key = seeded_ed25519_private_key(seed)
    return {
        "signing_private_key": signing_private_key,
        "identity_signing_key": _b64(_raw_public_key(signing_private_key.public_key())),
        "identity_dh_key": seeded_x25519_public_key_b64(seed + 1),
    }


def make_prekey_bundle_registration_payload(
    seed: int,
    username: str,
    opk_count: int = 3,
    signed_prekey_expires_at: datetime | None = None,
) -> tuple[dict[str, object], dict[str, object]]:
    identity = make_identity_material(seed)
    signed_prekey = make_signed_prekey_payload(
        seed + 100,
        prekey_id=deterministic_uuid(f"spk:{seed}"),
        expires_at=signed_prekey_expires_at,
    )
    payload = {
        "identity_signing_key": identity["identity_signing_key"],
        "identity_dh_key": identity["identity_dh_key"],
        "signed_prekey": signed_prekey,
        "bundle_signature": sign_bundle(
            signing_private_key=identity["signing_private_key"],
            username=username,
            identity_dh_key=identity["identity_dh_key"],
            signed_prekey=signed_prekey,
        ),
        "one_time_prekeys": [
            make_one_time_prekey_payload(
                seed + 200 + index,
                prekey_id=deterministic_uuid(f"opk:{seed}:{index}"),
            )
            for index in range(opk_count)
        ],
    }
    return payload, identity


def make_signed_prekey_replacement_payload(
    seed: int,
    username: str,
    identity: dict[str, object],
    signed_prekey_expires_at: datetime | None = None,
) -> dict[str, object]:
    signed_prekey = make_signed_prekey_payload(
        seed + 100,
        prekey_id=deterministic_uuid(f"spk:{seed}"),
        expires_at=signed_prekey_expires_at,
    )
    return {
        "signed_prekey": signed_prekey,
        "bundle_signature": sign_bundle(
            signing_private_key=identity["signing_private_key"],
            username=username,
            identity_dh_key=identity["identity_dh_key"],
            signed_prekey=signed_prekey,
        ),
    }


def make_one_time_prekey_upload_payload(seed: int, count: int = 2) -> dict[str, list[dict[str, str]]]:
    return {
        "one_time_prekeys": [
            make_one_time_prekey_payload(
                seed + index,
                prekey_id=deterministic_uuid(f"opk-upload:{seed}:{index}"),
            )
            for index in range(count)
        ]
    }


@pytest.fixture()
def test_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_path = tmp_path / "test.db"
    engine = create_engine(
        f"sqlite:///{db_path}",
        connect_args={"check_same_thread": False},
    )

    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    monkeypatch.setattr(database, "engine", engine)
    database.SessionFactory.configure(bind=engine)
    login_rate_limiter.reset()
    register_rate_limiter.reset()
    database.init_db()
    yield
    login_rate_limiter.reset()
    register_rate_limiter.reset()
    engine.dispose()


@pytest.fixture()
def client(test_db, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(credentials.time, "time", lambda: FIXED_TIMESTAMP)
    with TestClient(app) as test_client:
        yield test_client
