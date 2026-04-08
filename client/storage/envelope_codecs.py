from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Generic, TypeVar

from models.chat_message_status import ChatMessageStatus
from models.envelope import (
    ChatMessageEnvelope,
    DestructTimerUpdateEnvelope,
    EnvelopeType,
    MessageRejectedEnvelope,
    StorageRequiredEnvelope,
)
from models.message_destruct_timer_option import MessageDestructTimerOption
from storage.database_types import StorageRequiredEnvelopeTimelineRow


@dataclass(frozen=True, slots=True)
class EnvelopeRowMetadata:
    msg_id: str | None = None
    status: str | None = None
    expire_at: datetime | None = None


TEnvelope = TypeVar("TEnvelope", bound=StorageRequiredEnvelope)


class EnvelopeCodec(ABC, Generic[TEnvelope]):
    envelope_type: EnvelopeType
    envelope_class: type[TEnvelope]

    @abstractmethod
    def to_payload(self, envelope: TEnvelope) -> dict[str, Any]:
        ...

    def to_metadata(self, envelope: TEnvelope) -> EnvelopeRowMetadata:
        return EnvelopeRowMetadata()

    @abstractmethod
    def from_row(self, row: StorageRequiredEnvelopeTimelineRow, payload: dict[str, Any]) -> TEnvelope:
        ...


class ChatMessageEnvelopeCodec(EnvelopeCodec[ChatMessageEnvelope]):
    envelope_type = EnvelopeType.CHAT_MESSAGE
    envelope_class = ChatMessageEnvelope

    def to_payload(self, envelope: ChatMessageEnvelope) -> dict[str, Any]:
        return {
            "message_text": envelope.message_text,
            "ttl": envelope.ttl,
        }

    def to_metadata(self, envelope: ChatMessageEnvelope) -> EnvelopeRowMetadata:
        return EnvelopeRowMetadata(
            msg_id=envelope.msg_id,
            status=envelope.status.value,
            expire_at=envelope.expire_at,
        )

    def from_row(self, row: StorageRequiredEnvelopeTimelineRow, payload: dict[str, Any]) -> ChatMessageEnvelope:
        if row.msg_id is None or row.status is None:
            raise ValueError(f"Missing chat message metadata for timeline entry {row.id}")
        ttl_value = payload.get("ttl")
        ttl = None if ttl_value is None else int(ttl_value)
        return ChatMessageEnvelope(
            sender=row.sender,
            receiver=row.receiver,
            msg_id=row.msg_id,
            sent_at=row.sent_at,
            message_text=str(payload["message_text"]),
            ttl=ttl,
            expire_at=row.expire_at,
            status=ChatMessageStatus(row.status),
        )


class DestructTimerUpdateEnvelopeCodec(EnvelopeCodec[DestructTimerUpdateEnvelope]):
    envelope_type = EnvelopeType.DESTRUCT_TIMER_UPDATE
    envelope_class = DestructTimerUpdateEnvelope

    def to_payload(self, envelope: DestructTimerUpdateEnvelope) -> dict[str, Any]:
        return {
            "new_timer": envelope.new_timer.ttl_seconds,
        }

    def from_row(self, row: StorageRequiredEnvelopeTimelineRow, payload: dict[str, Any]) -> DestructTimerUpdateEnvelope:
        return DestructTimerUpdateEnvelope(
            sender=row.sender,
            receiver=row.receiver,
            new_timer=MessageDestructTimerOption(payload.get("new_timer")),
            sent_at=row.sent_at,
        )


class MessageRejectedEnvelopeCodec(EnvelopeCodec[MessageRejectedEnvelope]):
    envelope_type = EnvelopeType.MESSAGE_REJECTED
    envelope_class = MessageRejectedEnvelope

    def to_payload(self, envelope: MessageRejectedEnvelope) -> dict[str, Any]:
        return {
            "rejected_msg_id": envelope.rejected_msg_id,
        }

    def from_row(self, row: StorageRequiredEnvelopeTimelineRow, payload: dict[str, Any]) -> MessageRejectedEnvelope:
        return MessageRejectedEnvelope(
            sender=row.sender,
            receiver=row.receiver,
            sent_at=row.sent_at,
            rejected_msg_id=str(payload["rejected_msg_id"]),
        )


class EnvelopeCodecRegistry:
    def __init__(self) -> None:
        self._codecs_by_type: dict[EnvelopeType, EnvelopeCodec[Any]] = {}
        self._codecs_by_class: dict[type[StorageRequiredEnvelope], EnvelopeCodec[Any]] = {}

    def register(self, codec: EnvelopeCodec[Any]) -> None:
        self._codecs_by_type[codec.envelope_type] = codec
        self._codecs_by_class[codec.envelope_class] = codec

    def codec_for_envelope(self, envelope: StorageRequiredEnvelope) -> EnvelopeCodec[Any]:
        codec = self._codecs_by_class.get(type(envelope))
        if codec is None:
            raise TypeError(f"No codec registered for {type(envelope).__name__}")
        return codec

    def codec_for_type(self, envelope_type: EnvelopeType) -> EnvelopeCodec[Any]:
        codec = self._codecs_by_type.get(envelope_type)
        if codec is None:
            raise TypeError(f"No codec registered for {envelope_type.value}")
        return codec


def build_default_envelope_codec_registry() -> EnvelopeCodecRegistry:
    registry = EnvelopeCodecRegistry()
    registry.register(ChatMessageEnvelopeCodec())
    registry.register(DestructTimerUpdateEnvelopeCodec())
    registry.register(MessageRejectedEnvelopeCodec())
    return registry
