import json
import sys
import unittest
from datetime import datetime, timezone

CLIENT_ROOT = __import__("pathlib").Path(__file__).resolve().parents[1]
if str(CLIENT_ROOT) not in sys.path:
    sys.path.insert(0, str(CLIENT_ROOT))

from models.chat_message_status import ChatMessageStatus
from models.envelope import (
    ChatMessageEnvelope,
    DestructTimerUpdateEnvelope,
    EnvelopeType,
    TimestampEnvelope,
)
from models.message_destruct_timer_option import MessageDestructTimerOption
from protocol.envelope_protocol import EnvelopeProtocol


class EnvelopeProtocolSerializeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.protocol = EnvelopeProtocol()

    def test_serialize_chat_message(self) -> None:
        envelope = ChatMessageEnvelope(
            sender="alice",
            receiver="bob",
            msg_id="m1",
            sent_at=datetime(2026, 4, 5, 12, 0, 0, tzinfo=timezone.utc),
            message_text="hello",
            ttl=60,
            expire_at=datetime(2026, 4, 5, 12, 1, 0, tzinfo=timezone.utc),
            status=ChatMessageStatus.SENT,
        )

        raw = self.protocol.serialize_envelope(envelope)
        packet = json.loads(raw)

        self.assertEqual(packet["envelope_type"], EnvelopeType.CHAT_MESSAGE.value)
        self.assertEqual(packet["envelope_payload"]["sender"], "alice")
        self.assertEqual(packet["envelope_payload"]["sent_at"], "2026-04-05T12:00:00+00:00")
        self.assertEqual(packet["envelope_payload"]["message_text"], "hello")
        self.assertEqual(packet["envelope_payload"]["expire_at"], "2026-04-05T12:01:00+00:00")
        self.assertEqual(packet["envelope_payload"]["ttl"], 60)
        self.assertEqual(packet["envelope_payload"]["status"], ChatMessageStatus.SENT.value)

    def test_serialize_destruct_timer_update(self) -> None:
        envelope = DestructTimerUpdateEnvelope(
            sender="alice",
            receiver="bob",
            new_timer=MessageDestructTimerOption.FIVE_MINUTES,
            sent_at=datetime(2026, 4, 5, 12, 0, 0, tzinfo=timezone.utc),
        )

        raw = self.protocol.serialize_envelope(envelope)
        packet = json.loads(raw)

        self.assertEqual(packet["envelope_type"], EnvelopeType.DESTRUCT_TIMER_UPDATE.value)
        self.assertEqual(packet["envelope_payload"]["new_timer"], 300)
        self.assertEqual(packet["envelope_payload"]["sender"], "alice")
        self.assertEqual(packet["envelope_payload"]["receiver"], "bob")
        self.assertEqual(packet["envelope_payload"]["sent_at"], "2026-04-05T12:00:00+00:00")

    def test_serialize_local_use_only_raises(self) -> None:
        envelope = TimestampEnvelope(timestamp=datetime.now(tz=timezone.utc))
        with self.assertRaises(ValueError):
            self.protocol.serialize_envelope(envelope)


class EnvelopeProtocolDeserializeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.protocol = EnvelopeProtocol()

    def test_deserialize_chat_message(self) -> None:
        raw = json.dumps(
            {
                "envelope_type": "chat_message",
                "envelope_payload": {
                    "sender": "alice",
                    "receiver": "bob",
                    "msg_id": "m1",
                    "sent_at": "2026-04-05T12:00:00+00:00",
                    "message_text": "hello",
                    "ttl": "60",
                    "expire_at": "2026-04-05T12:01:00+00:00",
                    "status": ChatMessageStatus.DELIVERED.value,
                },
            }
        )

        envelope = self.protocol.deserialize_envelope(raw)

        self.assertIsInstance(envelope, ChatMessageEnvelope)
        self.assertEqual(envelope.sender, "alice")
        self.assertIsInstance(envelope.sent_at, datetime)
        self.assertIsInstance(envelope.expire_at, datetime)
        self.assertEqual(envelope.ttl, 60)
        self.assertEqual(envelope.message_text, "hello")
        self.assertEqual(envelope.status, ChatMessageStatus.DELIVERED)

    def test_deserialize_destruct_timer_update_with_value(self) -> None:
        raw = json.dumps(
            {
                "envelope_type": "destruct_timer_update",
                "envelope_payload": {
                    "sender": "alice",
                    "receiver": "bob",
                    "new_timer": 3600,
                    "sent_at": "2026-04-05T12:00:00+00:00",
                },
            }
        )

        envelope = self.protocol.deserialize_envelope(raw)

        self.assertIsInstance(envelope, DestructTimerUpdateEnvelope)
        self.assertEqual(envelope.new_timer, MessageDestructTimerOption.ONE_HOUR)

    def test_deserialize_destruct_timer_update_with_none(self) -> None:
        raw = json.dumps(
            {
                "envelope_type": "destruct_timer_update",
                "envelope_payload": {
                    "sender": "alice",
                    "receiver": "bob",
                    "new_timer": None,
                    "sent_at": "2026-04-05T12:00:00+00:00",
                },
            }
        )

        envelope = self.protocol.deserialize_envelope(raw)

        self.assertIsInstance(envelope, DestructTimerUpdateEnvelope)
        self.assertEqual(envelope.new_timer, MessageDestructTimerOption.OFF)

    def test_deserialize_invalid_json_raises(self) -> None:
        with self.assertRaises(ValueError):
            self.protocol.deserialize_envelope("{invalid")

    def test_deserialize_non_object_packet_raises(self) -> None:
        with self.assertRaises(ValueError):
            self.protocol.deserialize_envelope('["not-an-object"]')

    def test_deserialize_payload_not_object_raises(self) -> None:
        raw = json.dumps(
            {
                "envelope_type": "chat_message",
                "envelope_payload": "not-a-dict",
            }
        )
        with self.assertRaises(ValueError):
            self.protocol.deserialize_envelope(raw)

    def test_deserialize_unknown_type_raises(self) -> None:
        raw = json.dumps(
            {
                "envelope_type": "unknown",
                "envelope_payload": {},
            }
        )
        with self.assertRaises(ValueError):
            self.protocol.deserialize_envelope(raw)


if __name__ == "__main__":
    unittest.main()
