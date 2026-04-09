import json
from dataclasses import asdict
from datetime import datetime
from typing import Any

from models.chat_message_status import ChatMessageStatus
from models.envelope import (
    AcceptFriendRequestEnvelope,
    BaseEnvelope,
    CancelFriendRequestEnvelope,
    DeclineFriendRequestEnvelope,
    DeliveryAckEnvelope,
    EnvelopeType,
    FriendRequestEnvelope,
    MessageRejectedEnvelope,
    TemporarilyUseOnlyEnvelope
)
from models.message_destruct_timer_option import MessageDestructTimerOption


class EnvelopeProtocol:
    def serialize_envelope(self, envelope: BaseEnvelope) -> str:
        if isinstance(envelope, TemporarilyUseOnlyEnvelope):
            raise ValueError("`LocalUseOnlyEnvelope` cannot be transmitted")
        envelope_type = EnvelopeType.from_envelope(envelope)
        payload = self._serialize_envelope_payload(asdict(envelope))
        packet = {
            "envelope_type": envelope_type.value,
            "envelope_payload": payload,
        }
        return json.dumps(packet, ensure_ascii=False)

    def deserialize_envelope(self, raw: str) -> BaseEnvelope:
        try:
            packet = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise ValueError("Invalid envelope JSON payload.") from exc
        if not isinstance(packet, dict):
            raise ValueError("Envelope payload must be a JSON object.")

        envelope_type_raw = packet.get("envelope_type")
        envelope_payload_raw = packet.get("envelope_payload")
        if not isinstance(envelope_payload_raw, dict):
            raise ValueError("`envelope_payload` must be an object.")

        try:
            envelope_type = EnvelopeType(str(envelope_type_raw))
        except ValueError as exc:
            raise ValueError(f"Unknown envelope_type: {envelope_type_raw}") from exc

        envelope_class = envelope_type.to_envelope_class()
        payload = self._deserialize_envelope_payload(envelope_type, envelope_payload_raw)
        return envelope_class(**payload)

    def _serialize_envelope_payload(self, payload: dict[str, Any]) -> dict[str, Any]:
        encoded: dict[str, Any] = {}
        for key, value in payload.items():
            if isinstance(value, datetime):
                encoded[key] = value.isoformat()
            elif isinstance(value, MessageDestructTimerOption):
                encoded[key] = value.ttl_seconds
            else:
                encoded[key] = value
        return encoded

    def _deserialize_envelope_payload(self, envelope_type: EnvelopeType, payload: dict[str, Any]) -> dict[str, Any]:
        decoded = dict(payload)

        if envelope_type == EnvelopeType.CHAT_MESSAGE:
            decoded["sent_at"] = datetime.fromisoformat(decoded["sent_at"])
            decoded_expire_at = decoded.get("expire_at")
            decoded["expire_at"] = datetime.fromisoformat(decoded_expire_at) if decoded_expire_at else None
            raw_ttl = decoded.get("ttl")
            decoded["ttl"] = int(raw_ttl) if raw_ttl is not None else None
            decoded["status"] = ChatMessageStatus(str(decoded.get("status", ChatMessageStatus.SENT.value)))
            return decoded

        if envelope_type == EnvelopeType.DELIVERY_ACK:
            decoded["msg_id"] = str(decoded.get("msg_id", ""))
            return decoded

        if envelope_type == EnvelopeType.DESTRUCT_TIMER_UPDATE:
            decoded["sent_at"] = datetime.fromisoformat(decoded["sent_at"])
            raw_new_timer = decoded.get("new_timer")
            decoded["new_timer"] = (
                MessageDestructTimerOption.OFF
                if raw_new_timer is None
                else MessageDestructTimerOption(int(raw_new_timer))
            )
            return decoded

        if envelope_type == EnvelopeType.MESSAGE_REJECTED:
            decoded["sent_at"] = datetime.fromisoformat(decoded["sent_at"])
            decoded["rejected_msg_id"] = str(decoded.get("rejected_msg_id", ""))
            return decoded

        if envelope_type == EnvelopeType.FRIEND_REQUEST:
            decoded["sent_at"] = datetime.fromisoformat(decoded["sent_at"])
            decoded["request_id"] = str(decoded.get("request_id", ""))
            decoded["intro_message"] = str(decoded.get("intro_message", ""))
            return decoded

        if envelope_type in {
            EnvelopeType.ACCEPT_FRIEND_REQUEST,
            EnvelopeType.DECLINE_FRIEND_REQUEST,
            EnvelopeType.CANCEL_FRIEND_REQUEST,
        }:
            decoded["sent_at"] = datetime.fromisoformat(decoded["sent_at"])
            decoded["request_id"] = str(decoded.get("request_id", ""))
            return decoded

        return decoded
