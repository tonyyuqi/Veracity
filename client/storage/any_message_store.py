from __future__ import annotations

import json

from models.any_message import AnyMessage
from storage.database_types import AnyMessageRow, DatabaseBase
from storage.local_database import Database


class AnyMessageStore:
    def __init__(self, db: Database | None = None) -> None:
        self._db = db or Database()
        self._db.create_tables(DatabaseBase)

    def save_message(self, logged_in_username: str, any_message: AnyMessage) -> None:
        logged_in_username = _normalize_non_empty(logged_in_username, "owner_username")
        with self._db.session() as session:
            session.add(AnyMessageRow(
                username=logged_in_username,
                any_message=json.dumps(any_message.to_dict()),
            ))

    def all_messages(self, logged_in_username: str) -> list[AnyMessage]:
        logged_in_username = _normalize_non_empty(logged_in_username, "owner_username")
        with self._db.session() as session:
            rows = session.query(AnyMessageRow).filter_by(username=logged_in_username).all()
        messages = [AnyMessage.from_dict(json.loads(row.any_message)) for row in rows]
        return sorted(messages, key=lambda message: message.sent_at)

    def all_recent_contact_usernames(self, logged_in_username: str) -> set[str]:
        recent_contact_usernames = set()
        all_messages = self.all_messages(logged_in_username)
        for message in all_messages:
            recent_contact_usernames.add(message.sender)
            recent_contact_usernames.add(message.receiver)
        return recent_contact_usernames


def _normalize_non_empty(value: str, field_name: str) -> str:
    normalized = value.strip()
    if not normalized:
        raise ValueError(f"{field_name} cannot be empty")
    return normalized
