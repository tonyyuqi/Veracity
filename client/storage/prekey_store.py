from __future__ import annotations

import logging
from collections.abc import Sequence
from datetime import datetime, timezone
from typing import NamedTuple

from sqlalchemy import update

from crypto.secret_cipher import SecretCipher, SecretError
from storage.database_types import DatabaseBase, OneTimePreKeyRow, SignedPreKeyRow
from storage.local_database import Database
from storage.secret_key_provider import KeyringKeyProvider

logger = logging.getLogger(__name__)

_KEY_LENGTH = 32


class RawKeyPair(NamedTuple):
    """A prekey's raw key material. Used as input for saves."""

    prekey_id: str
    public_key: bytes   # 32 bytes raw X25519
    private_key: bytes  # 32 bytes raw X25519


class SignedPreKeyInfo(NamedTuple):
    """Current signed prekey metadata. No private key — for lifecycle queries only."""

    prekey_id: str
    public_key: bytes   # 32 bytes raw X25519
    expires_at: datetime


class PreKeyStore:
    _SIGNED_PURPOSE = "signed-prekey"
    _ONETIME_PURPOSE = "onetime-prekey"

    def __init__(
        self,
        db: Database | None = None,
        signed_cipher: SecretCipher | None = None,
        onetime_cipher: SecretCipher | None = None,
    ) -> None:
        self._db = db or Database()
        if signed_cipher is None or onetime_cipher is None:
            root_key = KeyringKeyProvider().get_root_key()
        self._signed_cipher = signed_cipher or SecretCipher.for_purpose(self._SIGNED_PURPOSE, root_key)
        self._onetime_cipher = onetime_cipher or SecretCipher.for_purpose(self._ONETIME_PURPOSE, root_key)
        self._db.create_tables(DatabaseBase)

    # --- Signed prekeys ---

    def save_signed_prekey(self, username: str, prekey: RawKeyPair, expires_at: datetime) -> None:
        username = _normalize_non_empty(username, "username")
        _normalize_non_empty(prekey.prekey_id, "prekey_id")
        _require_key_length(prekey.public_key, "public_key")
        _require_key_length(prekey.private_key, "private_key")
        expires_at = _canonicalize_utc(expires_at)

        with self._db.session() as session:
            session.execute(
                update(SignedPreKeyRow)
                .where(SignedPreKeyRow.username == username, SignedPreKeyRow.is_current.is_(True))
                .values(is_current=False),
            )
            session.add(SignedPreKeyRow(
                username=username,
                prekey_id=prekey.prekey_id,
                public_key=prekey.public_key,
                private_key_sealed=self._signed_cipher.seal_bytes(
                    prekey.private_key, context=f"{username}:{prekey.prekey_id}".encode(),
                ),
                expires_at=expires_at,
                is_current=True,
                created_at=datetime.now(timezone.utc),
            ))

    def get_signed_prekey_private(self, username: str, prekey_id: str) -> bytes | None:
        username = _normalize_non_empty(username, "username")
        prekey_id = _normalize_non_empty(prekey_id, "prekey_id")

        with self._db.session() as session:
            row = session.get(SignedPreKeyRow, (username, prekey_id))

        if row is None:
            return None

        try:
            return self._signed_cipher.open_bytes(
                row.private_key_sealed, context=f"{username}:{prekey_id}".encode(),
            )
        except SecretError as exc:
            logger.warning("Discarding unreadable signed prekey %s for %s: %s", prekey_id, username, exc)
            with self._db.session() as session:
                row = session.get(SignedPreKeyRow, (username, prekey_id))
                if row is not None:
                    session.delete(row)
            return None

    def get_current_signed_prekey(self, username: str) -> SignedPreKeyInfo | None:
        username = _normalize_non_empty(username, "username")

        with self._db.session() as session:
            row = (
                session.query(SignedPreKeyRow)
                .filter_by(username=username, is_current=True)
                .one_or_none()
            )

        if row is None:
            return None

        return SignedPreKeyInfo(
            prekey_id=row.prekey_id,
            public_key=row.public_key,
            expires_at=_ensure_utc(row.expires_at),
        )

    # --- One-time prekeys ---

    def save_onetime_prekeys(self, username: str, prekeys: Sequence[RawKeyPair]) -> int:
        username = _normalize_non_empty(username, "username")

        ids = [p.prekey_id for p in prekeys]
        if len(set(ids)) != len(ids):
            raise ValueError("prekey ids must be distinct")

        pub_keys = [p.public_key for p in prekeys]
        if len(set(pub_keys)) != len(pub_keys):
            raise ValueError("prekey public keys must be distinct")

        for prekey in prekeys:
            _normalize_non_empty(prekey.prekey_id, "prekey_id")
            _require_key_length(prekey.public_key, "public_key")
            _require_key_length(prekey.private_key, "private_key")

        with self._db.session() as session:
            for prekey in prekeys:
                session.add(OneTimePreKeyRow(
                    username=username,
                    prekey_id=prekey.prekey_id,
                    public_key=prekey.public_key,
                    private_key_sealed=self._onetime_cipher.seal_bytes(
                        prekey.private_key, context=f"{username}:{prekey.prekey_id}".encode(),
                    ),
                    created_at=datetime.now(timezone.utc),
                ))

        return len(prekeys)

    def consume_onetime_prekey(self, username: str, prekey_id: str) -> bytes | None:
        username = _normalize_non_empty(username, "username")
        prekey_id = _normalize_non_empty(prekey_id, "prekey_id")

        # Phase 1: DB operations inside session — read sealed value, delete row.
        # Crypto (unseal) happens OUTSIDE the session to keep transactions short
        # and consistent with the access_token_store pattern. If unseal fails,
        # the row is already gone — a corrupted OTP is useless anyway.
        with self._db.session() as session:
            row = session.get(OneTimePreKeyRow, (username, prekey_id))
            if row is None:
                return None
            sealed = row.private_key_sealed
            session.delete(row)

        # Phase 2: Unseal outside session.
        try:
            return self._onetime_cipher.open_bytes(
                sealed, context=f"{username}:{prekey_id}".encode(),
            )
        except SecretError as exc:
            logger.warning("Consumed but could not unseal OTP prekey %s for %s: %s", prekey_id, username, exc)
            return None

    def count_onetime_prekeys(self, username: str) -> int:
        username = _normalize_non_empty(username, "username")
        with self._db.session() as session:
            return session.query(OneTimePreKeyRow).filter_by(username=username).count()

    # --- Lifecycle ---

    def clear_all(self, username: str) -> None:
        username = _normalize_non_empty(username, "username")
        with self._db.session() as session:
            session.query(SignedPreKeyRow).filter_by(username=username).delete()
            session.query(OneTimePreKeyRow).filter_by(username=username).delete()


def _normalize_non_empty(value: str, field_name: str) -> str:
    normalized = value.strip()
    if not normalized:
        raise ValueError(f"{field_name} cannot be empty")
    return normalized


def _require_key_length(value: bytes, field_name: str) -> bytes:
    if len(value) != _KEY_LENGTH:
        raise ValueError(f"{field_name} must be {_KEY_LENGTH} bytes, got {len(value)}")
    return value


def _canonicalize_utc(dt: datetime) -> datetime:
    """Reject naive datetimes; convert any aware datetime to UTC."""
    if dt.tzinfo is None:
        raise ValueError("datetime must be timezone-aware")
    return dt.astimezone(timezone.utc)


def _ensure_utc(dt: datetime) -> datetime:
    """SQLite strips timezone info from datetimes. Re-attach UTC if missing."""
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)
