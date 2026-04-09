from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import Index, Integer, LargeBinary, String, Text, UniqueConstraint, text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from models.chat_message_status import ChatMessageStatus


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


class SessionSharedKeyRow(DatabaseBase):
    __tablename__ = "session_shared_keys"

    username: Mapped[str] = mapped_column(String, primary_key=True)
    peer_username: Mapped[str] = mapped_column(String, primary_key=True)
    shared_key_sealed: Mapped[str] = mapped_column(String, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        default=lambda: datetime.now(timezone.utc),
    )


class UnackedX3DHInitRow(DatabaseBase):
    """
    If this row exists, it means we have sent an outbound X3DH handshake,
    but still awaiting the recipient's first reply. We must persist this
    state and resend the init_metadata for every outbound message until
    we receive a reply message from the recipient, confirming the session.

    If we don't persist / resend everytime, then if the first packet of the
    conversation (which is the only one containing X3DH init metadata) is lost
    in transit, then the convesation is permanently broken for both parties.
    
    Thus, this row can ONLY be deleted when we receive a reply / confirmation.
    """
    __tablename__ = "unacked_x3dh_inits"

    username: Mapped[str] = mapped_column(String, primary_key=True)
    peer_username: Mapped[str] = mapped_column(String, primary_key=True)
    init_metadata_sealed: Mapped[str] = mapped_column(String, nullable=False)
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


class StorageRequiredEnvelopeTimelineRow(DatabaseBase):
    __tablename__ = "storage_required_envelope_timeline"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner_username: Mapped[str] = mapped_column(String, nullable=False, index=True)
    envelope_type: Mapped[str] = mapped_column(String, nullable=False)
    sender: Mapped[str] = mapped_column(String, nullable=False)
    receiver: Mapped[str] = mapped_column(String, nullable=False)
    sent_at: Mapped[datetime] = mapped_column(nullable=False)
    envelope_payload_id: Mapped[int] = mapped_column(Integer, nullable=False)


class ChatMessageEnvelopeRow(DatabaseBase):
    __tablename__ = "chat_message_envelopes"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    msg_id: Mapped[str] = mapped_column(String, nullable=False, index=True)
    ttl: Mapped[int | None] = mapped_column(Integer, nullable=True)
    expire_at: Mapped[datetime | None] = mapped_column(nullable=True, index=True)
    status: Mapped[str] = mapped_column(String, nullable=False, default=ChatMessageStatus.SENT.value, index=True)
    sealed_message_text: Mapped[str] = mapped_column(Text, nullable=False)


class DestructTimerUpdateEnvelopeRow(DatabaseBase):
    __tablename__ = "destruct_timer_update_envelopes"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    sealed_new_timer: Mapped[str] = mapped_column(Text, nullable=False)


class MessageRejectedEnvelopeRow(DatabaseBase):
    __tablename__ = "message_rejected_envelopes"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    sealed_rejected_msg_id: Mapped[str] = mapped_column(Text, nullable=False)


class RecentContactRow(DatabaseBase):
    __tablename__ = "recent_contacts"
    owner_username: Mapped[str] = mapped_column(String, primary_key=True)
    sealed_contact_username: Mapped[str] = mapped_column(Text, primary_key=True)
    updated_at: Mapped[datetime] = mapped_column(default=lambda: datetime.now(timezone.utc))


class ContactRow(DatabaseBase):
    __tablename__ = "contacts"
    owner_username: Mapped[str] = mapped_column(String, primary_key=True)
    sealed_contact_username: Mapped[str] = mapped_column(Text, primary_key=True)
    updated_at: Mapped[datetime] = mapped_column(default=lambda: datetime.now(timezone.utc))


class BlockedContactRow(DatabaseBase):
    __tablename__ = "blocked_contacts"
    owner_username: Mapped[str] = mapped_column(String, primary_key=True)
    sealed_blocked_username: Mapped[str] = mapped_column(Text, primary_key=True)
