from __future__ import annotations

import os
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker


class Database:
    def __init__(self, db_path: str | Path | None = None) -> None:
        client_root = Path(__file__).resolve().parent.parent
        env_db_path = os.environ.get("VERACITY_CLIENT_DB_PATH", "")
        resolved = Path(db_path or env_db_path or "data/veracity_client.db")
        self.db_path = resolved if resolved.is_absolute() else client_root / resolved
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

        self._engine = create_engine(
            f"sqlite+pysqlite:///{self.db_path}",
            connect_args={"timeout": 5.0},
            future=True,
        )
        event.listen(self._engine, "connect", self._set_sqlite_pragma)
        self._session_factory = sessionmaker(bind=self._engine, expire_on_commit=False)

    @contextmanager
    def session(self) -> Iterator[Session]:
        with self._session_factory.begin() as s:
            yield s

    def create_tables(self, base: type[DeclarativeBase]) -> None:
        base.metadata.create_all(self._engine)

    @staticmethod
    def _set_sqlite_pragma(dbapi_connection, _connection_record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.close()
