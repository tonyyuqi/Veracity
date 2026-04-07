from __future__ import annotations

from datetime import datetime, timezone

from crypto.secret_cipher import SecretCipher
from storage.database_types import ContactRow, DatabaseBase
from storage.local_database import Database
from storage.secret_key_provider import KeyringKeyProvider


class ContactStore:
    _PURPOSE = "contact"

    def __init__(self, db: Database | None = None, cipher: SecretCipher | None = None) -> None:
        self._db = db or Database()
        self._cipher = cipher or SecretCipher.for_purpose(self._PURPOSE, KeyringKeyProvider().get_root_key())
        self._db.create_tables(DatabaseBase)

    def all_contact_usernames(self, logged_in_username: str) -> set[str]:
        owner_username = _normalize_non_empty(logged_in_username, "owner_username")
        with self._db.session() as session:
            rows = session.query(ContactRow).filter_by(owner_username=owner_username).all()
        return {
            self._cipher.open_text(
                row.sealed_contact_username,
                context=self._field_context(owner_username),
            )
            for row in rows
        }

    def upsert_contact(self, logged_in_username: str, contact_username: str) -> None:
        owner_username = _normalize_non_empty(logged_in_username, "owner_username")
        normalized_contact_username = contact_username.strip()
        if not normalized_contact_username:
            return

        now = datetime.now(timezone.utc)
        with self._db.session() as session:
            existing = None
            rows = session.query(ContactRow).filter_by(owner_username=owner_username).all()
            for row in rows:
                decrypted_username = self._cipher.open_text(
                    row.sealed_contact_username,
                    context=self._field_context(owner_username),
                )
                if decrypted_username == normalized_contact_username:
                    existing = row
                    break

            if existing is None:
                session.add(ContactRow(
                    owner_username=owner_username,
                    sealed_contact_username=self._cipher.seal_text(
                        normalized_contact_username,
                        context=self._field_context(owner_username),
                    ),
                    updated_at=now,
                ))
            else:
                existing.updated_at = now

    def remove_contact(self, logged_in_username: str, contact_username: str) -> bool:
        owner_username = _normalize_non_empty(logged_in_username, "owner_username")
        normalized_contact_username = _normalize_non_empty(contact_username, "contact_username")
        with self._db.session() as session:
            rows = session.query(ContactRow).filter_by(owner_username=owner_username).all()
            for row in rows:
                decrypted_username = self._cipher.open_text(
                    row.sealed_contact_username,
                    context=self._field_context(owner_username),
                )
                if decrypted_username != normalized_contact_username:
                    continue
                session.delete(row)
                return True
            return False

    def is_contact(self, logged_in_username: str, contact_username: str) -> bool:
        owner_username = _normalize_non_empty(logged_in_username, "owner_username")
        normalized_contact_username = _normalize_non_empty(contact_username, "contact_username")
        return normalized_contact_username in self.all_contact_usernames(owner_username)

    @staticmethod
    def _field_context(owner_username: str) -> bytes:
        return f"{owner_username}:contact_username".encode("utf-8")


def _normalize_non_empty(value: str, field_name: str) -> str:
    normalized = value.strip()
    if not normalized:
        raise ValueError(f"{field_name} cannot be empty")
    return normalized
