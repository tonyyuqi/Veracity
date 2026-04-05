from __future__ import annotations

from datetime import datetime, timezone
from sqlalchemy.orm import Session

from storage.database_types import DatabaseBase, RecentContactRow
from storage.local_database import Database


class RecentContactStore:
    def __init__(self, db: Database | None = None) -> None:
        self._db = db or Database()
        self._db.create_tables(DatabaseBase)

    def all_recent_contact_usernames(self, logged_in_username: str) -> set[str]:
        owner_username = _normalize_non_empty(logged_in_username, "owner_username")
        with self._db.session() as session:
            rows = session.query(RecentContactRow).filter_by(username=owner_username).all()
        return {row.contact_username for row in rows}

    def upsert_recent_contact(self, logged_in_username: str, contact_username: str) -> None:
        with self._db.session() as session:
            self.add_new_recent_contact(session, logged_in_username, contact_username)

    def add_new_recent_contact(self, session: Session, logged_in_username: str, new_recent_contact_username: str) -> None:
        normalized_owner_username = _normalize_non_empty(logged_in_username, "owner_username")
        now = datetime.now(timezone.utc)
        normalized_new_recent_contact_username = new_recent_contact_username.strip()
        if not normalized_new_recent_contact_username or normalized_new_recent_contact_username == normalized_owner_username:
            return
        existing = session.get(RecentContactRow, (normalized_owner_username, normalized_new_recent_contact_username))
        if existing is None:
            session.add(RecentContactRow(
                username=normalized_owner_username,
                contact_username=normalized_new_recent_contact_username,
                updated_at=now,
            ))
        else:
            existing.updated_at = now


def _normalize_non_empty(value: str, field_name: str) -> str:
    normalized = value.strip()
    if not normalized:
        raise ValueError(f"{field_name} cannot be empty")
    return normalized
