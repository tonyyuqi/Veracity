"""
Database engine and session management for Project Veracity server.
"""

from pathlib import Path

from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import sessionmaker

from config import cfg
from models import Base

_server_root = Path(__file__).parent
_db_url = f"sqlite:///{_server_root / cfg.database.filename}"

engine = create_engine(_db_url, echo=cfg.database.echo)


@event.listens_for(engine, "connect")
def _set_sqlite_pragma(dbapi_connection, connection_record):
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys = ON")
    cursor.execute("PRAGMA secure_delete = ON")
    cursor.execute("PRAGMA journal_mode = DELETE")
    cursor.close()


SessionFactory = sessionmaker(bind=engine)


def init_db() -> None:
    """Create all tables defined in models.py (skips existing ones)."""
    Base.metadata.create_all(engine)


def get_session():
    """Open a transactional session: auto-commits on clean exit, auto-rolls back on exception."""
    return SessionFactory.begin()


def vacuum() -> None:
    """Reclaim disk space and physically erase deleted data."""
    with engine.connect() as conn:
        conn.execute(text("VACUUM"))
        conn.commit()
