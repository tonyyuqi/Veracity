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


class RatchetStateRow(DatabaseBase):
    """Per-peer Double Ratchet session state, encrypted at rest with SecretCipher.

    The state_sealed blob contains a JSON object with all ratchet state variables
    (root key, chain keys, DH keypair, counters, skipped message keys) plus
    session metadata (identity keys, initiator flag).  Integrity is guaranteed
    by SecretCipher's AES-256-GCM-SIV AEAD tag — no separate MAC needed.
    """
    __tablename__ = "ratchet_states"

    username: Mapped[str] = mapped_column(String, primary_key=True)
    peer_username: Mapped[str] = mapped_column(String, primary_key=True)
    state_sealed: Mapped[str] = mapped_column(Text, nullable=False)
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
    is_trusted: Mapped[bool] = mapped_column(default=False, nullable=False)
    first_seen_at: Mapped[datetime] = mapped_column(
        default=lambda: datetime.now(timezone.utc),
    )
    last_seen_at: Mapped[datetime] = mapped_column(
        default=lambda: datetime.now(timezone.utc),
    )


class StorageRequiredEnvelopeTimelineRow(DatabaseBase):
    __tablename__ = "storage_required_envelope_timeline"
    __table_args__ = (
        Index(
            "ix_storage_required_envelope_owner_peer_id",
            "owner_username",
            "peer_username",
            "id",
        ),
        Index(
            "ix_storage_required_envelope_owner_peer_type_sent_at",
            "owner_username",
            "peer_username",
            "envelope_type",
            "sent_at",
        ),
        Index(
            "ix_storage_required_envelope_owner_type_msg_id",
            "owner_username",
            "envelope_type",
            "msg_id",
        ),
        Index(
            "ix_storage_required_envelope_owner_type_request_id",
            "owner_username",
            "envelope_type",
            "request_id",
        ),
        Index(
            "ix_storage_required_envelope_owner_type_expire_at",
            "owner_username",
            "envelope_type",
            "expire_at",
        ),
        Index(
            "ix_storage_required_envelope_owner_type_status_peer",
            "owner_username",
            "envelope_type",
            "status",
            "peer_username",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner_username: Mapped[str] = mapped_column(String, nullable=False, index=True)
    peer_username: Mapped[str] = mapped_column(String, nullable=False, index=True)
    envelope_type: Mapped[str] = mapped_column(String, nullable=False, index=True)
    sender: Mapped[str] = mapped_column(String, nullable=False)
    receiver: Mapped[str] = mapped_column(String, nullable=False)
    sent_at: Mapped[datetime] = mapped_column(nullable=False, index=True)
    msg_id: Mapped[str | None] = mapped_column(String, nullable=True, index=True)
    request_id: Mapped[str | None] = mapped_column(String, nullable=True, index=True)
    status: Mapped[str | None] = mapped_column(
        String,
        nullable=True,
        default=ChatMessageStatus.SENT.value,
        index=True,
    )
    expire_at: Mapped[datetime | None] = mapped_column(nullable=True, index=True)
    sealed_payload: Mapped[str] = mapped_column(Text, nullable=False)


class RecentContactRow(DatabaseBase):
    __tablename__ = "recent_contacts"
    owner_username: Mapped[str] = mapped_column(String, primary_key=True)
    sealed_contact_username: Mapped[str] = mapped_column(Text, primary_key=True)
    updated_at: Mapped[datetime] = mapped_column(default=lambda: datetime.now(timezone.utc))


class PendingPeerRelationshipRow(DatabaseBase):
    __tablename__ = "pending_peer_relationships"
    __table_args__ = (
        Index(
            "ix_pending_peer_relationships_owner_state",
            "owner_username",
            "pending_state",
        ),
    )

    owner_username: Mapped[str] = mapped_column(String, primary_key=True)
    peer_username: Mapped[str] = mapped_column(String, primary_key=True)
    pending_state: Mapped[str] = mapped_column(String, nullable=False, index=True)
    active_request_id: Mapped[str] = mapped_column(String, nullable=False, index=True)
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
