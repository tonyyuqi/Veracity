"""
Database models for Project Veracity server.
SQLAlchemy 2.0+ Declarative style with Mapped type annotations.

All persisted public keys and signatures are stored as padded standard Base64
strings.
"""

from datetime import datetime, timezone
import uuid

from sqlalchemy import ForeignKey, Index, Integer, String, UniqueConstraint, text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(primary_key=True, default=lambda: str(uuid.uuid4()))
    username: Mapped[str] = mapped_column(String(30), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(256))
    otp_secret: Mapped[str] = mapped_column(String(32))
    active_device_id: Mapped[str | None] = mapped_column(String(36), default=None)
    created_at: Mapped[datetime] = mapped_column(default=lambda: datetime.now(timezone.utc))
    sessions: Mapped[list["Session"]] = relationship(back_populates="user")
    devices: Mapped[list["Device"]] = relationship(back_populates="user")


class Session(Base):
    __tablename__ = "sessions"

    id: Mapped[str] = mapped_column(primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    device_id: Mapped[str | None] = mapped_column(ForeignKey("devices.id"), index=True, default=None)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    created_at: Mapped[datetime] = mapped_column(default=lambda: datetime.now(timezone.utc))
    expires_at: Mapped[datetime] = mapped_column()
    revoked_at: Mapped[datetime | None] = mapped_column(default=None)
    last_used_at: Mapped[datetime] = mapped_column(default=lambda: datetime.now(timezone.utc))

    user: Mapped["User"] = relationship(back_populates="sessions")


class Device(Base):
    __tablename__ = "devices"

    id: Mapped[str] = mapped_column(primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(default=lambda: datetime.now(timezone.utc))

    # Ed25519/X25519 public keys are stored as padded standard Base64 strings (44 chars).
    # ik_pub_sig: Ed25519 signing identity public key.
    # ik_pub_dh: X25519 Diffie-Hellman identity public key.
    ik_pub_sig: Mapped[str] = mapped_column(String(44))
    ik_pub_dh: Mapped[str] = mapped_column(String(44))

    user: Mapped["User"] = relationship(back_populates="devices")
    signed_prekeys: Mapped[list["SignedPreKey"]] = relationship(back_populates="device")
    onetime_prekeys: Mapped[list["OneTimePrekey"]] = relationship(back_populates="device")


class SignedPreKey(Base):
    __tablename__ = "signed_prekeys"
    # Equivalent SQL:
    #   PRIMARY KEY (device_id, prekey_id)
    # Effect: signed prekey ids are unique per device, not globally.
    #
    # Equivalent SQL:
    #   CREATE UNIQUE INDEX uq_signed_prekeys_current_device
    #   ON signed_prekeys(device_id) WHERE is_current = 1;
    # Effect: at most one current signed prekey per device.
    #
    # Equivalent SQL:
    #   CREATE UNIQUE INDEX uq_signed_prekeys_device_public_key
    #   ON signed_prekeys(device_id, public_key);
    # Effect: no duplicate signed prekey public key per device.
    __table_args__ = (
        Index(
            "uq_signed_prekeys_current_device",
            "device_id",
            unique=True,
            sqlite_where=text("is_current = 1"),
        ),
        UniqueConstraint(
            "device_id",
            "public_key",
            name="uq_signed_prekeys_device_public_key",
        ),
    )

    device_id: Mapped[str] = mapped_column(ForeignKey("devices.id"), primary_key=True)
    prekey_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    public_key: Mapped[str] = mapped_column(String(44))
    bundle_signature: Mapped[str] = mapped_column(String(88))
    expires_at: Mapped[datetime] = mapped_column()
    is_current: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(default=lambda: datetime.now(timezone.utc))
    replaced_at: Mapped[datetime | None] = mapped_column(default=None)

    device: Mapped["Device"] = relationship(back_populates="signed_prekeys")


class OneTimePrekey(Base):
    __tablename__ = "onetime_prekeys"
    # Equivalent SQL:
    #   PRIMARY KEY (device_id, prekey_id)
    # Effect: one-time prekey ids are unique per device, not globally.
    #
    # Equivalent SQL:
    #   CREATE UNIQUE INDEX uq_onetime_prekeys_device_public_key
    #   ON onetime_prekeys(device_id, public_key);
    # Effect: no duplicate one-time prekey public key per device.
    __table_args__ = (
        UniqueConstraint(
            "device_id",
            "public_key",
            name="uq_onetime_prekeys_device_public_key",
        ),
    )

    device_id: Mapped[str] = mapped_column(ForeignKey("devices.id"), primary_key=True)
    prekey_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    public_key: Mapped[str] = mapped_column(String(44))
    created_at: Mapped[datetime] = mapped_column(default=lambda: datetime.now(timezone.utc))

    device: Mapped["Device"] = relationship(back_populates="onetime_prekeys")


class QueuedPacket(Base):
    __tablename__ = "queued_packets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    recipient: Mapped[str] = mapped_column(String(20), index=True)
    sender: Mapped[str] = mapped_column(String(20))
    payload: Mapped[str] = mapped_column()
    recipient_device_id: Mapped[str | None] = mapped_column(String(36), default=None)
    created_at: Mapped[datetime] = mapped_column(default=lambda: datetime.now(timezone.utc))
    expires_at: Mapped[datetime] = mapped_column(index=True)


class RecipientDeviceTrust(Base):
    __tablename__ = "recipient_device_trust"

    sender_username: Mapped[str] = mapped_column(String(20), primary_key=True)
    recipient_username: Mapped[str] = mapped_column(String(20), primary_key=True)
    trusted_device_id: Mapped[str] = mapped_column(String(36))
    first_seen_at: Mapped[datetime] = mapped_column(default=lambda: datetime.now(timezone.utc))
    updated_at: Mapped[datetime] = mapped_column(default=lambda: datetime.now(timezone.utc))
