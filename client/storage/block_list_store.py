from __future__ import annotations

from crypto.secret_cipher import SecretCipher
from storage.database_types import BlockedContactRow, DatabaseBase
from storage.local_database import Database
from storage.secret_key_provider import KeyringKeyProvider


class BlockListStore:
    _PURPOSE = "blocked-contact"

    def __init__(self, db: Database | None = None) -> None:
        self._db = db or Database()
        self._cipher = SecretCipher.for_purpose(self._PURPOSE, KeyringKeyProvider().get_root_key())
        self._db.create_tables(DatabaseBase)

    def all_blocked_usernames(self, logged_in_username: str) -> set[str]:
        owner_username = _normalize_non_empty(logged_in_username, "owner_username")
        with self._db.session() as session:
            rows = session.query(BlockedContactRow).filter_by(owner_username=owner_username).all()
        return {
            self._cipher.open_text(
                row.sealed_blocked_username,
                context=self._field_context(owner_username),
            )
            for row in rows
        }

    def add_blocked_username(self, logged_in_username: str, blocked_username: str) -> bool:
        owner_username = _normalize_non_empty(logged_in_username, "owner_username")
        normalized_blocked_username = _normalize_non_empty(blocked_username, "blocked_username")
        if normalized_blocked_username in self.all_blocked_usernames(owner_username):
            return False
        with self._db.session() as session:
            session.add(BlockedContactRow(
                owner_username=owner_username,
                sealed_blocked_username=self._cipher.seal_text(
                    normalized_blocked_username,
                    context=self._field_context(owner_username),
                ),
            ))
        return True

    def remove_blocked_username(self, logged_in_username: str, blocked_username: str) -> bool:
        owner_username = _normalize_non_empty(logged_in_username, "owner_username")
        normalized_blocked_username = _normalize_non_empty(blocked_username, "blocked_username")
        with self._db.session() as session:
            rows = session.query(BlockedContactRow).filter_by(owner_username=owner_username).all()
            for row in rows:
                decrypted_username = self._cipher.open_text(
                    row.sealed_blocked_username,
                    context=self._field_context(owner_username),
                )
                if decrypted_username != normalized_blocked_username:
                    continue
                session.delete(row)
                return True
            return False

    def is_blocked(self, logged_in_username: str, blocked_username: str) -> bool:
        owner_username = _normalize_non_empty(logged_in_username, "owner_username")
        normalized_blocked_username = _normalize_non_empty(blocked_username, "blocked_username")
        return normalized_blocked_username in self.all_blocked_usernames(owner_username)

    @staticmethod
    def _field_context(owner_username: str) -> bytes:
        return f"{owner_username}:blocked_username".encode("utf-8")


def _normalize_non_empty(value: str, field_name: str) -> str:
    normalized = value.strip()
    if not normalized:
        raise ValueError(f"{field_name} cannot be empty")
    return normalized
