from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Any

from models.message_destruct_timer_option import MessageDestructTimerOption


class AnyMessageType(StrEnum):
    MESSAGE = "message"
    TIMESTAMP = "timestamp"
    DESTRUCT_TIMER_UPDATE = "destruct_timer_update"
    READ_RECEIPT = "read_receipt"


@dataclass(slots=True)
class AnyMessage:
    type: AnyMessageType
    sender: str
    sent_at: datetime
    receiver: str
    seq: int
    message_id: str = ""
    ttl: MessageDestructTimerOption | None = None
    is_seen: bool = False # TODO: make this optional
    data_payload: str = ""

    def is_outgoing(self, logged_in_user_id: str) -> bool:
        return self.sender == logged_in_user_id

    def to_dict(self) -> dict[str, Any]:
        return {
            "type": self.type,
            "sender": self.sender,
            "sent_at": self.sent_at.isoformat(),
            "receiver": self.receiver,
            "seq": self.seq,
            "message_id": self.message_id,
            "ttl": self.ttl.ttl_seconds if self.ttl else None,
            "is_seen": self.is_seen,
            "data_payload": self.data_payload,
        }

    def to_json(self) -> str:
        payload = {
            "type": self.type.value,
            "sender": self.sender,
            "sent_at": self.sent_at.isoformat(),
            "receiver": self.receiver,
            "seq": self.seq,
            "message_id": self.message_id,
            "ttl": self.ttl.ttl_seconds if self.ttl else None,
            "is_seen": self.is_seen,
            "data_payload": self.data_payload,
        }
        return json.dumps(payload, ensure_ascii=False)

    @classmethod
    def from_dict(cls, raw_message: dict[str, Any]) -> "AnyMessage":
        sent_at_raw = raw_message.get("sent_at")
        if isinstance(sent_at_raw, datetime):
            sent_at = sent_at_raw
        elif isinstance(sent_at_raw, str):
            sent_at = datetime.fromisoformat(sent_at_raw)
        else:
            raise ValueError("Invalid sent_at value in message payload.")

        return cls(
            type=AnyMessageType(str(raw_message.get("type", "message"))),
            sender=str(raw_message.get("sender") or raw_message.get("sent_from", "")),
            sent_at=sent_at,
            receiver=str(raw_message.get("receiver", "")),
            seq=int(raw_message.get("seq", 0)),
            message_id=str(raw_message.get("message_id", "")),
            ttl=cls._parse_ttl(raw_message.get("ttl")),
            is_seen=bool(raw_message.get("is_seen", False)),
            data_payload=str(raw_message.get("data_payload", "") or ""),
        )

    @classmethod
    def from_json(cls, json_str: str) -> "AnyMessage":
        return cls.from_dict(json.loads(json_str))

    @staticmethod
    def _parse_ttl(raw_ttl: Any) -> MessageDestructTimerOption | None:
        if raw_ttl is None:
            return None
        return MessageDestructTimerOption.from_ttl_seconds(int(raw_ttl))
