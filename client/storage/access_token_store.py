from __future__ import annotations

import logging
from datetime import datetime, timezone

from crypto.secret_cipher import SecretCipher, SecretError
from storage.database_types import AccessTokenRow, DatabaseBase, LastLoginStateRow
from storage.local_database import Database
from storage.secret_key_provider import KeyringKeyProvider

logger = logging.getLogger(__name__)


class AccessTokenStore:
    _LAST_LOGIN_ROW_ID = 1
    _PURPOSE = "access-token"

    def __init__(self, db: Database | None = None, cipher: SecretCipher | None = None) -> None:
        self._db = db or Database()
        self._cipher = cipher or SecretCipher.for_purpose(self._PURPOSE, KeyringKeyProvider().get_root_key())
        self._db.create_tables(DatabaseBase)

    def save_access_token(self, username: str, access_token: str) -> None:
        username = self._normalize_non_empty(username, "username")
        access_token = self._normalize_non_empty(access_token, "access_token")
        with self._db.session() as session:
            session.merge(AccessTokenRow(
                username=username,
                token_b64=self._cipher.seal_text(access_token, context=username.encode()),
                updated_at=datetime.now(timezone.utc),
            ))

    def get_access_token(self, username: str) -> str | None:
        username = self._normalize_non_empty(username, "username")
        with self._db.session() as session:
            row = session.get(AccessTokenRow, username)

        if row is None:
            return None

        try:
            return self._cipher.open_text(row.token_b64, context=username.encode())
        except SecretError as exc:
            logger.warning("Discarding unreadable stored access token for %s: %s", username, exc)
            self.delete_access_token(username)
            return None

    def delete_access_token(self, username: str) -> bool:
        username = self._normalize_non_empty(username, "username")
        with self._db.session() as session:
            row = session.get(AccessTokenRow, username)
            if row is None:
                return False
            session.delete(row)
            return True

    def set_last_login_username(self, username: str) -> None:
        username = self._normalize_non_empty(username, "username")
        with self._db.session() as session:
            session.merge(LastLoginStateRow(id=self._LAST_LOGIN_ROW_ID, username=username))

    def get_last_login_username(self) -> str | None:
        with self._db.session() as session:
            row = session.get(LastLoginStateRow, self._LAST_LOGIN_ROW_ID)
        return row.username if row else None

    def clear_last_login_username(self) -> bool:
        with self._db.session() as session:
            row = session.get(LastLoginStateRow, self._LAST_LOGIN_ROW_ID)
            if row is None:
                return False
            session.delete(row)
            return True

    @staticmethod
    def _normalize_non_empty(value: str, field_name: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError(f"{field_name} cannot be empty")
        return normalized
