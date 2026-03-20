"""
Database engine and session management for Project Veracity server.
"""

from contextlib import contextmanager
from pathlib import Path

from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from config import cfg
from models import Base

_server_root = Path(__file__).parent
_db_url = f"sqlite:///{_server_root / cfg.database.filename}"

engine = create_engine(_db_url, echo=cfg.database.echo)


@event.listens_for(engine, "connect")
def _set_sqlite_pragma(dbapi_connection, connection_record):
    """SQLite does not enforce foreign keys by default. Enable on every connection."""
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


SessionFactory = sessionmaker(bind=engine)


def init_db() -> None:
    """Create all tables defined in models.py (skips existing ones)."""
    Base.metadata.create_all(engine)


@contextmanager
def get_session():
    session = SessionFactory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
