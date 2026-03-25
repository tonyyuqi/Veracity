from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timezone

from crypto.secret_cipher import SecretCipher, SecretError
from storage.database_types import DatabaseBase, IdentityKeyRow
from storage.local_database import Database
from storage.secret_key_provider import KeyringKeyProvider

logger = logging.getLogger(__name__)

_KEY_LENGTH = 32


@dataclass(frozen=True, slots=True)
class IdentityKeys:
    """
    This is the decrypted view of a local identity. 
    All byte fields are 32-byte raw key material.
    """

    device_id: str
    signing_pub: bytes
    signing_priv: bytes
    dh_pub: bytes
    dh_priv: bytes


class IdentityKeyStore:
    _PURPOSE = "identity-key"

    def __init__(self, db: Database | None = None, cipher: SecretCipher | None = None) -> None:
        self._db = db or Database()
        self._cipher = cipher or SecretCipher.for_purpose(self._PURPOSE, KeyringKeyProvider().get_root_key())
        self._db.create_tables(DatabaseBase)

    def save(self, username: str, keys: IdentityKeys) -> None:
        username = _normalize_non_empty(username, "username")
        _normalize_non_empty(keys.device_id, "device_id")
        _require_key_length(keys.signing_pub, "signing_pub")
        _require_key_length(keys.signing_priv, "signing_priv")
        _require_key_length(keys.dh_pub, "dh_pub")
        _require_key_length(keys.dh_priv, "dh_priv")

        signing_ctx = f"{username}:signing".encode()
        dh_ctx = f"{username}:dh".encode()
        signing_priv_sealed = self._cipher.seal_bytes(keys.signing_priv, context=signing_ctx)
        dh_priv_sealed = self._cipher.seal_bytes(keys.dh_priv, context=dh_ctx)

        row = IdentityKeyRow(
            username=username,
            device_id=keys.device_id,
            signing_pub=keys.signing_pub,
            signing_priv_sealed=signing_priv_sealed,
            dh_pub=keys.dh_pub,
            dh_priv_sealed=dh_priv_sealed,
            created_at=datetime.now(timezone.utc),
        )
        with self._db.session() as session:
            session.merge(row)

    def get(self, username: str) -> IdentityKeys | None:
        username = _normalize_non_empty(username, "username")
        with self._db.session() as session:
            row = session.get(IdentityKeyRow, username)

        if row is None:
            return None

        signing_ctx = f"{username}:signing".encode()
        dh_ctx = f"{username}:dh".encode()
        try:
            signing_priv = self._cipher.open_bytes(row.signing_priv_sealed, context=signing_ctx)
            dh_priv = self._cipher.open_bytes(row.dh_priv_sealed, context=dh_ctx)
        except SecretError as exc:
            logger.warning("Discarding unreadable identity keys for %s: %s", username, exc)
            self.delete(username)
            return None

        return IdentityKeys(
            device_id=row.device_id,
            signing_pub=row.signing_pub,
            signing_priv=signing_priv,
            dh_pub=row.dh_pub,
            dh_priv=dh_priv,
        )

    def delete(self, username: str) -> bool:
        username = _normalize_non_empty(username, "username")
        with self._db.session() as session:
            row = session.get(IdentityKeyRow, username)
            if row is None:
                return False
            session.delete(row)
            return True


def _normalize_non_empty(value: str, field_name: str) -> str:
    normalized = value.strip()
    if not normalized:
        raise ValueError(f"{field_name} cannot be empty")
    return normalized


def _require_key_length(value: bytes, field_name: str) -> bytes:
    if len(value) != _KEY_LENGTH:
        raise ValueError(f"{field_name} must be {_KEY_LENGTH} bytes, got {len(value)}")
    return value
