from __future__ import annotations

import logging
from datetime import datetime, timezone

from crypto.secret_cipher import SecretCipher, SecretError
from storage.database_types import DatabaseBase, SessionSharedKeyRow
from storage.local_database import Database
from storage.secret_key_provider import KeyringKeyProvider

logger = logging.getLogger(__name__)

_KEY_LENGTH = 32


class SessionKeyStore:
    _PURPOSE = "session-shared-key"

    def __init__(self, db: Database | None = None, cipher: SecretCipher | None = None) -> None:
        self._db = db or Database()
        self._cipher = cipher or SecretCipher.for_purpose(self._PURPOSE, KeyringKeyProvider().get_root_key())
        self._db.create_tables(DatabaseBase)

    def save_shared_key(self, username: str, peer_username: str, shared_key: bytes) -> None:
        username = _normalize_non_empty(username, "username")
        peer_username = _normalize_non_empty(peer_username, "peer_username")
        _require_key_length(shared_key, "shared_key")
        context = _make_context(username, peer_username)
        sealed = self._cipher.seal_bytes(shared_key, context=context)

        with self._db.session() as session:
            session.merge(
                SessionSharedKeyRow(
                    username=username,
                    peer_username=peer_username,
                    shared_key_sealed=sealed,
                    updated_at=datetime.now(timezone.utc),
                )
            )

    def get_shared_key(self, username: str, peer_username: str) -> bytes | None:
        username = _normalize_non_empty(username, "username")
        peer_username = _normalize_non_empty(peer_username, "peer_username")

        with self._db.session() as session:
            row = session.get(SessionSharedKeyRow, (username, peer_username))
        if row is None:
            return None

        try:
            raw = self._cipher.open_bytes(row.shared_key_sealed, context=_make_context(username, peer_username))
        except SecretError as exc:
            logger.warning("Discarding unreadable shared key for %s->%s: %s", username, peer_username, exc)
            self.delete_shared_key(username, peer_username)
            return None
        if len(raw) != _KEY_LENGTH:
            logger.warning("Discarding invalid shared key length for %s->%s: got %d", username, peer_username, len(raw))
            self.delete_shared_key(username, peer_username)
            return None
        return raw

    def delete_shared_key(self, username: str, peer_username: str) -> bool:
        username = _normalize_non_empty(username, "username")
        peer_username = _normalize_non_empty(peer_username, "peer_username")
        with self._db.session() as session:
            row = session.get(SessionSharedKeyRow, (username, peer_username))
            if row is None:
                return False
            session.delete(row)
            return True

    def clear_all_for_user(self, username: str) -> None:
        username = _normalize_non_empty(username, "username")
        with self._db.session() as session:
            session.query(SessionSharedKeyRow).filter_by(username=username).delete()


def _normalize_non_empty(value: str, field_name: str) -> str:
    normalized = value.strip()
    if not normalized:
        raise ValueError(f"{field_name} cannot be empty")
    return normalized


def _require_key_length(value: bytes, field_name: str) -> bytes:
    if len(value) != _KEY_LENGTH:
        raise ValueError(f"{field_name} must be {_KEY_LENGTH} bytes, got {len(value)}")
    return value


def _make_context(username: str, peer_username: str) -> bytes:
    return f"{username}:{peer_username}".encode("utf-8")
