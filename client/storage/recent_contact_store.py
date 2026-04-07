from __future__ import annotations

from datetime import datetime, timezone
from sqlalchemy.orm import Session

from crypto.secret_cipher import SecretCipher
from storage.database_types import DatabaseBase, RecentContactRow
from storage.local_database import Database
from storage.secret_key_provider import KeyringKeyProvider


class RecentContactStore:
    _PURPOSE = "recent-contact"

    def __init__(self, db: Database | None = None, cipher: SecretCipher | None = None) -> None:
        self._db = db or Database()
        self._cipher = cipher or SecretCipher.for_purpose(self._PURPOSE, KeyringKeyProvider().get_root_key())
        self._db.create_tables(DatabaseBase)

    def all_recent_contact_usernames(self, logged_in_username: str) -> set[str]:
        owner_username = _normalize_non_empty(logged_in_username, "owner_username")
        with self._db.session() as session:
            rows = session.query(RecentContactRow).filter_by(owner_username=owner_username).all()
        return {
            self._cipher.open_text(
                row.sealed_contact_username,
                context=self._field_context(owner_username),
            )
            for row in rows
        }

    def upsert_recent_contact(self, logged_in_username: str, contact_username: str) -> None:
        with self._db.session() as session:
            self.add_new_recent_contact(session, logged_in_username, contact_username)

    def add_new_recent_contact(self, session: Session, logged_in_username: str, new_recent_contact_username: str) -> None:
        normalized_owner_username = _normalize_non_empty(logged_in_username, "owner_username")
        now = datetime.now(timezone.utc)
        normalized_new_recent_contact_username = new_recent_contact_username.strip()
        if not normalized_new_recent_contact_username:
            return
        existing = None
        rows = session.query(RecentContactRow).filter_by(owner_username=normalized_owner_username).all()
        for row in rows:
            decrypted_username = self._cipher.open_text(
                row.sealed_contact_username,
                context=self._field_context(normalized_owner_username),
            )
            if decrypted_username == normalized_new_recent_contact_username:
                existing = row
                break

        if existing is None:
            session.add(RecentContactRow(
                owner_username=normalized_owner_username,
                sealed_contact_username=self._cipher.seal_text(
                    normalized_new_recent_contact_username,
                    context=self._field_context(normalized_owner_username),
                ),
                updated_at=now,
            ))
        else:
            existing.updated_at = now

    @staticmethod
    def _field_context(owner_username: str) -> bytes:
        return f"{owner_username}:recent_contact_username".encode("utf-8")


def _normalize_non_empty(value: str, field_name: str) -> str:
    normalized = value.strip()
    if not normalized:
        raise ValueError(f"{field_name} cannot be empty")
    return normalized
