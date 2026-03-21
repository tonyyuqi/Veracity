from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import Integer, String
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class LocalDatabaseBaseType(DeclarativeBase):
    pass


class AccessTokenDatabaseType(LocalDatabaseBaseType):
    __tablename__ = "access_tokens"

    username: Mapped[str] = mapped_column(String, primary_key=True)
    token_b64: Mapped[str] = mapped_column(String, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(default=lambda: datetime.now(timezone.utc))


class LastLoginStateDatabaseType(LocalDatabaseBaseType):
    __tablename__ = "last_login_state"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    username: Mapped[str] = mapped_column(String, nullable=False)
