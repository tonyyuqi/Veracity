from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import Index, Integer, LargeBinary, String, Text, UniqueConstraint, text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class DatabaseBase(DeclarativeBase):
    pass


class AccessTokenRow(DatabaseBase):
    __tablename__ = "access_tokens"

    username: Mapped[str] = mapped_column(String, primary_key=True)
    token_b64: Mapped[str] = mapped_column(String, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(default=lambda: datetime.now(timezone.utc))


class LastLoginStateRow(DatabaseBase):
    __tablename__ = "last_login_state"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    username: Mapped[str] = mapped_column(String, nullable=False)


class IdentityKeyRow(DatabaseBase):
    __tablename__ = "identity_keys"

    username: Mapped[str] = mapped_column(String, primary_key=True)
    device_id: Mapped[str] = mapped_column(String(36), nullable=False)
    signing_pub: Mapped[bytes] = mapped_column(LargeBinary(32), nullable=False)
    signing_priv_sealed: Mapped[str] = mapped_column(String, nullable=False)
    dh_pub: Mapped[bytes] = mapped_column(LargeBinary(32), nullable=False)
    dh_priv_sealed: Mapped[str] = mapped_column(String, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        default=lambda: datetime.now(timezone.utc),
    )


class SignedPreKeyRow(DatabaseBase):
    __tablename__ = "signed_prekeys"
    __table_args__ = (
        UniqueConstraint("username", "public_key"),
        Index(
            "uq_signed_prekeys_current_username",
            "username",
            unique=True,
            sqlite_where=text("is_current = 1"),
        ),
    )

    username: Mapped[str] = mapped_column(String, primary_key=True)
    prekey_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    public_key: Mapped[bytes] = mapped_column(LargeBinary(32), nullable=False)
    private_key_sealed: Mapped[str] = mapped_column(String, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(nullable=False)
    is_current: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(
        default=lambda: datetime.now(timezone.utc),
    )


class OneTimePreKeyRow(DatabaseBase):
    __tablename__ = "onetime_prekeys"
    __table_args__ = (
        UniqueConstraint("username", "public_key"),
    )

    username: Mapped[str] = mapped_column(String, primary_key=True)
    prekey_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    public_key: Mapped[bytes] = mapped_column(LargeBinary(32), nullable=False)
    private_key_sealed: Mapped[str] = mapped_column(String, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        default=lambda: datetime.now(timezone.utc),
    )


class PeerIdentityRow(DatabaseBase):
    __tablename__ = "peer_identities"

    username: Mapped[str] = mapped_column(String, primary_key=True)
    peer_username: Mapped[str] = mapped_column(String, primary_key=True)
    peer_device_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    signing_pub: Mapped[bytes] = mapped_column(LargeBinary(32), nullable=False)
    dh_pub: Mapped[bytes] = mapped_column(LargeBinary(32), nullable=False)
    first_seen_at: Mapped[datetime] = mapped_column(
        default=lambda: datetime.now(timezone.utc),
    )


class AnyMessageRow(DatabaseBase):
    __tablename__ = "any_messages"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String, nullable=False, index=True)
    any_message: Mapped[str] = mapped_column(Text, nullable=False)
