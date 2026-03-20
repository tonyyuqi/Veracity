from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker


class LocalDatabase:
    def __init__(self, db_path: str | Path = "data/veracity_client.db", timeout_seconds: float = 5.0) -> None:
        client_root = Path(__file__).resolve().parent.parent
        resolved_path = Path(db_path)
        self.db_path = resolved_path if resolved_path.is_absolute() else client_root / resolved_path
        self.timeout_seconds = timeout_seconds
        self._engine: Engine | None = None
        self._session_factory: sessionmaker[Session] | None = None

    def setup(self) -> None:
        """Create the database file and initialize the engine."""
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        _ = self.engine

    @contextmanager
    def session(self) -> Iterator[Session]:
        """Open an ORM session with transactional commit/rollback."""
        with self.session_factory() as orm_session:
            try:
                yield orm_session
                orm_session.commit()
            except Exception:
                orm_session.rollback()
                raise

    @property
    def engine(self) -> Engine:
        if self._engine is None:
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
            self._engine = create_engine(
                f"sqlite+pysqlite:///{self.db_path}",
                connect_args={"timeout": self.timeout_seconds},
                future=True,
            )
            event.listen(self._engine, "connect", self._set_sqlite_pragma)
        return self._engine

    @property
    def session_factory(self) -> sessionmaker[Session]:
        if self._session_factory is None:
            self._session_factory = sessionmaker(bind=self.engine, expire_on_commit=False)
        return self._session_factory

    def create_tables(self, base: type[DeclarativeBase]) -> None:
        base.metadata.create_all(self.engine)

    @staticmethod
    def _set_sqlite_pragma(dbapi_connection, _connection_record) -> None:
        """Enable SQLite safety/performance pragmas on every new connection."""
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.close()
