from __future__ import annotations

import json
from dataclasses import dataclass
from enum import StrEnum


class PacketType(StrEnum):
    MESSAGE_PACKET = "message_packet"
    MESSAGE_WITH_X3DH_INIT_PACKET = "message_with_x3dh_init_packet"


@dataclass(frozen=True, slots=True)
class MessagePacket:
    sealed_message: str


@dataclass(frozen=True, slots=True)
class MessageWithX3DHInitPacket(MessagePacket):
    ik_pub_initiator: str
    ek_pub_initiator: str
    spk_id_responder: str
    opk_id_responder: str | None


class MessagingPacketProtocol:
    _PACKET_TYPE_FIELD = "packet_type"
    _VERSION_FIELD = "v"
    _SEALED_MESSAGE_FIELD = "sealed_message"
    _VERSION = 1

    def serialize_message_packet(self, packet: MessagePacket) -> str:
        return json.dumps(
            {
                self._PACKET_TYPE_FIELD: PacketType.MESSAGE_PACKET.value,
                self._VERSION_FIELD: self._VERSION,
                self._SEALED_MESSAGE_FIELD: packet.sealed_message,
            },
            ensure_ascii=False,
        )

    def serialize_x3dh_init_packet(self, packet: MessageWithX3DHInitPacket) -> str:
        return json.dumps(
            {
                self._PACKET_TYPE_FIELD: PacketType.MESSAGE_WITH_X3DH_INIT_PACKET.value,
                self._VERSION_FIELD: self._VERSION,
                "ik_pub_initiator": packet.ik_pub_initiator,
                "ek_pub_initiator": packet.ek_pub_initiator,
                "spk_id_responder": packet.spk_id_responder,
                "opk_id_responder": packet.opk_id_responder,
                self._SEALED_MESSAGE_FIELD: packet.sealed_message,
            },
            ensure_ascii=False,
        )

    def deserialize_packet(self, raw: str) -> MessagePacket | None:
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            return None
        if not isinstance(data, dict):
            return None
        packet_type_raw = data.get(self._PACKET_TYPE_FIELD)
        if not isinstance(packet_type_raw, str):
            return None

        try:
            packet_type = PacketType(packet_type_raw)
        except ValueError:
            return None

        if packet_type is PacketType.MESSAGE_PACKET:
            sealed = data.get(self._SEALED_MESSAGE_FIELD)
            if not isinstance(sealed, str) or not sealed:
                return None
            return MessagePacket(sealed_message=sealed)

        ik_pub_initiator = data.get("ik_pub_initiator")
        ek_pub_initiator = data.get("ek_pub_initiator")
        spk_id_responder = data.get("spk_id_responder")
        opk_id_responder = data.get("opk_id_responder")
        sealed = data.get(self._SEALED_MESSAGE_FIELD)
        if not isinstance(ik_pub_initiator, str) or not ik_pub_initiator:
            return None
        if not isinstance(ek_pub_initiator, str) or not ek_pub_initiator:
            return None
        if not isinstance(spk_id_responder, str) or not spk_id_responder:
            return None
        if opk_id_responder is not None and not isinstance(opk_id_responder, str):
            return None
        if not isinstance(sealed, str) or not sealed:
            return None
        return MessageWithX3DHInitPacket(
            sealed_message=sealed,
            ik_pub_initiator=ik_pub_initiator,
            ek_pub_initiator=ek_pub_initiator,
            spk_id_responder=spk_id_responder,
            opk_id_responder=opk_id_responder,
        )
