from __future__ import annotations

import json
from dataclasses import dataclass
from enum import StrEnum


class PacketType(StrEnum):
    MESSAGE = "msg"
    X3DH_INIT = "x3dh_init"


@dataclass(frozen=True, slots=True)
class MessagePacket:
    sealed_message: str


@dataclass(frozen=True, slots=True)
class X3DHInitPacket:
    ik_pub_initiator: str
    ek_pub: str
    spk_id: str
    opk_id: str | None
    sealed_message: str


class MessagingPacketProtocol:
    _PACKET_TYPE_FIELD = "packet_type"
    _VERSION_FIELD = "v"
    _SEALED_MESSAGE_FIELD = "sealed_message"
    _VERSION = 1

    def serialize_message_packet(self, packet: MessagePacket) -> str:
        return json.dumps(
            {
                self._PACKET_TYPE_FIELD: PacketType.MESSAGE.value,
                self._VERSION_FIELD: self._VERSION,
                self._SEALED_MESSAGE_FIELD: packet.sealed_message,
            },
            ensure_ascii=False,
        )

    def serialize_x3dh_init_packet(self, packet: X3DHInitPacket) -> str:
        return json.dumps(
            {
                self._PACKET_TYPE_FIELD: PacketType.X3DH_INIT.value,
                self._VERSION_FIELD: self._VERSION,
                "ik_pub_initiator": packet.ik_pub_initiator,
                "ek_pub": packet.ek_pub,
                "spk_id": packet.spk_id,
                "opk_id": packet.opk_id,
                self._SEALED_MESSAGE_FIELD: packet.sealed_message,
            },
            ensure_ascii=False,
        )

    def deserialize_packet(self, raw: str) -> MessagePacket | X3DHInitPacket | None:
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

        if packet_type is PacketType.MESSAGE:
            sealed = data.get(self._SEALED_MESSAGE_FIELD)
            if not isinstance(sealed, str) or not sealed:
                return None
            return MessagePacket(sealed_message=sealed)

        ik_pub_initiator = data.get("ik_pub_initiator")
        ek_pub = data.get("ek_pub")
        spk_id = data.get("spk_id")
        opk_id = data.get("opk_id")
        sealed = data.get(self._SEALED_MESSAGE_FIELD)
        if not isinstance(ik_pub_initiator, str) or not ik_pub_initiator:
            return None
        if not isinstance(ek_pub, str) or not ek_pub:
            return None
        if not isinstance(spk_id, str) or not spk_id:
            return None
        if opk_id is not None and not isinstance(opk_id, str):
            return None
        if not isinstance(sealed, str) or not sealed:
            return None
        return X3DHInitPacket(
            ik_pub_initiator=ik_pub_initiator,
            ek_pub=ek_pub,
            spk_id=spk_id,
            opk_id=opk_id,
            sealed_message=sealed,
        )
