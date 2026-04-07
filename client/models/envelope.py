from __future__ import annotations

"""A unified datatype across multiple layers"""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from models.chat_message_status import ChatMessageStatus
from models.message_destruct_timer_option import MessageDestructTimerOption


# During network transmission, a dictionary should be constructed in the payload section, containing two fields:
# 1. envelope_type: `EnvelopeType`
# 2. envelope_payload
# NOTE: The envelope_payload must be a subclass of `BaseEnvelope` (excluding `LocalUseOnlyEnvelope`).
# See the Crypto layer for encryption. Both envelope_type and envelope_payload should be encrypted.


class EnvelopeType(StrEnum):
    """For finding the right envelope type when deserializing packets from the network layer"""
    CHAT_MESSAGE = "chat_message"
    READ_ACK = "read_ack"
    DESTRUCT_TIMER_UPDATE = "destruct_timer_update"
    MESSAGE_REJECTED = "message_rejected"
    TIMESTAMP = "timestamp"

    @staticmethod
    def network_envelope_types() -> dict["EnvelopeType", type["BaseEnvelope"]]:
        return {
            EnvelopeType.CHAT_MESSAGE: ChatMessageEnvelope,
            EnvelopeType.READ_ACK: ReadAckEnvelope,
            EnvelopeType.DESTRUCT_TIMER_UPDATE: DestructTimerUpdateEnvelope,
            EnvelopeType.MESSAGE_REJECTED: MessageRejectedEnvelope,
        }

    @classmethod
    def from_envelope(cls, envelope: "BaseEnvelope") -> "EnvelopeType":
        for envelope_type, envelope_class in cls.network_envelope_types().items():
            if isinstance(envelope, envelope_class):
                return envelope_type
        raise ValueError(f"Unsupported envelope class: {type(envelope).__name__}")

    def to_envelope_class(self) -> type["BaseEnvelope"]:
        envelope_class = self.network_envelope_types().get(self)
        if envelope_class is None:
            raise ValueError(f"Unsupported envelope_type: {self.value}")
        return envelope_class


@dataclass
class BaseEnvelope:
    pass


@dataclass
class TemporarilyUseOnlyEnvelope(BaseEnvelope):
    """Envelopes inheriting from this class shall only be used for better UI!"""
    pass


@dataclass
class StorageRequiredEnvelope(BaseEnvelope):
    """Envelopes inheriting from this class shall be used stored in local storage."""
    sender: str
    receiver: str
    sent_at: datetime


@dataclass
class ChatMessageEnvelope(StorageRequiredEnvelope):
    msg_id: str
    message_text: str
    ttl: int | None
    expire_at: datetime | None
    status: ChatMessageStatus

    def is_outgoing(self, logged_in_user_id: str) -> bool:
        return self.sender == logged_in_user_id


@dataclass
class ReadAckEnvelope(BaseEnvelope):
    msg_id: str


@dataclass
class DestructTimerUpdateEnvelope(StorageRequiredEnvelope):
    new_timer: MessageDestructTimerOption


@dataclass
class MessageRejectedEnvelope(StorageRequiredEnvelope):
    rejected_msg_id: str

    @property
    def display_text(self) -> str:
        return "You are not in the recipient's contacts and cannot send more messages."


@dataclass
class TimestampEnvelope(TemporarilyUseOnlyEnvelope):
    """This class is only used in the UI layer and shall not be persisted to the database."""
    timestamp: datetime
