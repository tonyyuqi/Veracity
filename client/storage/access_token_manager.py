from __future__ import annotations

import os
from datetime import datetime, timezone
from pathlib import Path

from crypto.access_token_crypto import AccessTokenCrypto
from storage.database_types import AccessTokenDatabaseType, LastLoginStateDatabaseType
from storage.local_database import LocalDatabase


class AccessTokenManager:
    _KEY_FILENAME = "access_token_manager_aes256.key"
    _LAST_LOGIN_USERNAME_ROW_ID = 1

    def __init__(self, db: LocalDatabase | None = None, master_key_path: str | Path | None = None) -> None:
        self.db = db or LocalDatabase()
        self._master_key_path = self._resolve_or_use_default_master_key_path(master_key_path)  # Resolve where to store/load the AES master key
        self._master_key = self._load_or_create_master_key()
        self._crypto = AccessTokenCrypto(self._master_key)
        self.db.setup()
        AccessTokenDatabaseType.metadata.create_all(self.db.engine)

    def save_access_token(self, username: str, access_token: str) -> None:
        normalized_username = self._normalize_non_empty(username, "username")
        normalized_access_token = self._normalize_non_empty(access_token, "access_token")

        encoded_token = self._crypto.encrypt_and_encode(normalized_access_token.encode("utf-8"))
        with self.db.session() as orm_session:
            token_row = orm_session.get(AccessTokenDatabaseType, normalized_username)
            if token_row is None:
                token_row = AccessTokenDatabaseType(
                    username=normalized_username,
                    token_b64=encoded_token,
                    updated_at=datetime.now(timezone.utc),
                )
                orm_session.add(token_row)
                return
            token_row.token_b64 = encoded_token
            token_row.updated_at = datetime.now(timezone.utc)

    def get_access_token(self, username: str) -> str | None:
        normalized_username = self._normalize_non_empty(username, "username")
        with self.db.session() as orm_session:
            token_row = orm_session.get(AccessTokenDatabaseType, normalized_username)
        if token_row is None:
            return None
        token_bytes = self._crypto.decode_and_decrypt(token_row.token_b64)
        return token_bytes.decode("utf-8")

    def delete_access_token(self, username: str) -> bool:
        normalized_username = self._normalize_non_empty(username, "username")
        with self.db.session() as orm_session:
            token_row = orm_session.get(AccessTokenDatabaseType, normalized_username)
            if token_row is None:
                return False
            orm_session.delete(token_row)
            return True

    def set_last_login_username(self, username: str) -> None:
        normalized_username = self._normalize_non_empty(username, "username")
        with self.db.session() as orm_session:
            state_row = orm_session.get(LastLoginStateDatabaseType, self._LAST_LOGIN_USERNAME_ROW_ID)
            if state_row is None:
                state_row = LastLoginStateDatabaseType(id=self._LAST_LOGIN_USERNAME_ROW_ID, username=normalized_username)
                orm_session.add(state_row)
                return
            state_row.username = normalized_username

    def get_last_login_username(self) -> str | None:
        with self.db.session() as orm_session:
            state_row = orm_session.get(LastLoginStateDatabaseType, self._LAST_LOGIN_USERNAME_ROW_ID)
        if state_row is None:
            return None
        return state_row.username

    def clear_last_login_username(self) -> bool:
        with self.db.session() as orm_session:
            state_row = orm_session.get(LastLoginStateDatabaseType, self._LAST_LOGIN_USERNAME_ROW_ID)
            if state_row is None:
                return False
            orm_session.delete(state_row)
            return True

    @staticmethod
    def _normalize_non_empty(value: str, field_name: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError(f"{field_name} cannot be empty")
        return normalized

    def _resolve_or_use_default_master_key_path(self, master_key_path: str | Path | None) -> Path:
        if master_key_path is None:
            return self._default_master_key_path()

        resolved = Path(master_key_path).expanduser()
        if not resolved.is_absolute():
            resolved = Path.cwd() / resolved
        return resolved.resolve()

    def _default_master_key_path(self) -> Path:
        client_root = Path(__file__).resolve().parent.parent
        return client_root / "data" / self._KEY_FILENAME

    def _load_or_create_master_key(self) -> bytes:
        self._master_key_path.parent.mkdir(parents=True, exist_ok=True)
        if self._master_key_path.exists():
            key = self._master_key_path.read_bytes()
            if len(key) != 32:
                raise ValueError("Invalid AES-256 key file length")
            return key

        key = AccessTokenCrypto.generate_master_key()
        self._master_key_path.write_bytes(key)
        os.chmod(self._master_key_path, 0o600)
        return key
