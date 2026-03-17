import base64
from datetime import datetime, timezone
import hashlib
import hmac
from pathlib import Path
import sys
from urllib.parse import parse_qs, urlparse

SERVER_ROOT = Path(__file__).resolve().parents[1]
if str(SERVER_ROOT) not in sys.path:
    sys.path.insert(0, str(SERVER_ROOT))

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event

import database
from config import cfg
from main import app
from services.auth import credentials
from services.auth.rate_limit import login_rate_limiter

FIXED_TIMESTAMP = 1_800_000_000
FIXED_UTC_NOW = datetime.fromtimestamp(FIXED_TIMESTAMP, timezone.utc)


def _totp_code(secret: bytes, at_time: int, digits: int, period: int) -> str:
    counter = at_time // period
    mac = hmac.new(secret, counter.to_bytes(8, "big"), hashlib.sha1).digest()
    offset = mac[-1] & 0x0F
    truncated = int.from_bytes(mac[offset : offset + 4], "big") & 0x7FFFFFFF
    value = truncated % (10**digits)
    return f"{value:0{digits}d}"


def otp_from_uri(otp_uri: str, at_time: int) -> str:
    query = parse_qs(urlparse(otp_uri).query)
    secret_b32 = query["secret"][0]
    secret = base64.b32decode(secret_b32, casefold=True)
    return _totp_code(
        secret,
        at_time,
        digits=cfg.auth.totp_digits,
        period=cfg.auth.totp_period_seconds,
    )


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
    database.init_db()
    yield
    login_rate_limiter.reset()
    engine.dispose()


@pytest.fixture()
def client(test_db):
    credentials._now_utc = lambda: FIXED_UTC_NOW
    with TestClient(app) as test_client:
        yield test_client
