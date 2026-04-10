import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import MagicMock

CLIENT_ROOT = Path(__file__).resolve().parents[1]
if str(CLIENT_ROOT) not in sys.path:
    sys.path.insert(0, str(CLIENT_ROOT))

from models.chat_message_status import ChatMessageStatus
from models.envelope import DestructTimerUpdateEnvelope
from models.message_destruct_timer_option import MessageDestructTimerOption
from network.messaging_api import (
    PeerIdentitySnapshot,
    SendPacketResult,
    ServerRefusedAck,
    TrustRecipientDeviceResult,
)
from services.peer_identity_service import PeerIdentityService
from services.messaging_service import MessagingService
from storage.local_database import Database
from storage.peer_identity_store import PeerIdentityStore


class MessagingServiceTests(unittest.TestCase):
    def test_send_message_marks_send_failed_when_server_unreachable(self) -> None:
        messaging_protocol = MagicMock()
        messaging_protocol.send_message.return_value = SendPacketResult(submitted=False)
        envelope_service = MagicMock()
        envelope_service.get_latest_destruct_timer_option.return_value = MessageDestructTimerOption.OFF
        contacts_service = MagicMock()
        contacts_service.is_contact.return_value = True
        blocking_service = MagicMock()
        blocking_service.is_blocked.return_value = False
        recent_contacts = MagicMock()

        service = MessagingService(
            logged_in_username="alice",
            messaging_protocol=messaging_protocol,
            blocking_service=blocking_service,
            contacts_service=contacts_service,
            envelope_service=envelope_service,
            recent_contact_service=recent_contacts,
        )

        observed_statuses: list[ChatMessageStatus] = []
        service.subscribe_to_message_status_updates(lambda _msg_id, status: observed_statuses.append(status))

        message = service.send_message_to_contact("bob", "hello")

        self.assertIsNotNone(message)
        assert message is not None
        self.assertEqual(message.status, ChatMessageStatus.SEND_FAILED)
        self.assertEqual(
            observed_statuses,
            [ChatMessageStatus.SEND_FAILED],
        )
        envelope_service.save_envelope.assert_called_once()
        envelope_service.update_chat_message_status.assert_called_once_with(
            "alice",
            message.msg_id,
            ChatMessageStatus.SEND_FAILED,
        )

    def test_send_message_persists_server_refused_status_and_blocks_future_chat(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            peer_identity_service = PeerIdentityService(
                logged_in_username="alice",
                peer_identity_store=PeerIdentityStore(Database(Path(tmp_dir) / "peer.db")),
            )
            peer_identity_service.record_new_peer_identity("bob", "dev-1", b"\x01" * 32, b"\x02" * 32)

            messaging_protocol = MagicMock()
            messaging_protocol.send_message.return_value = SendPacketResult(
                submitted=False,
                server_refused_ack=ServerRefusedAck(
                    reason="recipient_device_changed",
                    peer_identity=PeerIdentitySnapshot(
                        peer_username="bob",
                        peer_device_id="dev-2",
                        identity_signing_key=b"\x03" * 32,
                        identity_dh_key=b"\x04" * 32,
                    ),
                ),
            )
            envelope_service = MagicMock()
            envelope_service.get_latest_destruct_timer_option.return_value = MessageDestructTimerOption.OFF
            contacts_service = MagicMock()
            contacts_service.is_contact.return_value = True
            blocking_service = MagicMock()
            blocking_service.is_blocked.return_value = False
            recent_contacts = MagicMock()

            service = MessagingService(
                logged_in_username="alice",
                messaging_protocol=messaging_protocol,
                blocking_service=blocking_service,
                contacts_service=contacts_service,
                envelope_service=envelope_service,
                recent_contact_service=recent_contacts,
                peer_identity_service=peer_identity_service,
            )

            message = service.send_message_to_contact("bob", "hello")

            self.assertIsNotNone(message)
            self.assertEqual(message.status, ChatMessageStatus.SERVER_REFUSED)
            envelope_service.save_envelope.assert_called_once()
            recent_contacts.add_recent_contact_if_missing.assert_not_called()
            self.assertFalse(service.is_contact_identity_trusted("bob"))

    def test_trust_contact_identity_updates_server_before_local_trust(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            peer_identity_service = PeerIdentityService(
                logged_in_username="alice",
                peer_identity_store=PeerIdentityStore(Database(Path(tmp_dir) / "peer.db")),
            )
            peer_identity_service.record_new_peer_identity("bob", "dev-2", b"\x03" * 32, b"\x04" * 32, trust_if_first_seen=False)

            messaging_protocol = MagicMock()
            messaging_protocol.trust_recipient_device.return_value = TrustRecipientDeviceResult(
                True,
                "Recipient device trusted.",
            )
            messaging_protocol.rebuild_session.return_value = True
            envelope_service = MagicMock()
            contacts_service = MagicMock()
            blocking_service = MagicMock()
            recent_contacts = MagicMock()

            service = MessagingService(
                logged_in_username="alice",
                messaging_protocol=messaging_protocol,
                blocking_service=blocking_service,
                contacts_service=contacts_service,
                envelope_service=envelope_service,
                recent_contact_service=recent_contacts,
                peer_identity_service=peer_identity_service,
            )

            is_success, _message, trust_envelope = service.trust_contact_identity("bob")

            self.assertTrue(is_success)
            self.assertIsNotNone(trust_envelope)
            messaging_protocol.trust_recipient_device.assert_called_once_with("bob", "dev-2")
            messaging_protocol.rebuild_session.assert_called_once_with("bob")
            envelope_service.save_envelope.assert_called_once()
            self.assertTrue(service.is_contact_identity_trusted("bob"))

    def test_contact_identity_fingerprint_view_uses_last_trusted_identity(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            peer_identity_service = PeerIdentityService(
                logged_in_username="alice",
                peer_identity_store=PeerIdentityStore(Database(Path(tmp_dir) / "peer.db")),
            )
            peer_identity_service.record_new_peer_identity("bob", "dev-1", b"\x01" * 32, b"\x02" * 32)
            peer_identity_service.record_new_peer_identity("bob", "dev-2", b"\x03" * 32, b"\x04" * 32, trust_if_first_seen=False)

            service = MessagingService(
                logged_in_username="alice",
                messaging_protocol=MagicMock(),
                blocking_service=MagicMock(),
                contacts_service=MagicMock(),
                envelope_service=MagicMock(),
                recent_contact_service=MagicMock(),
                peer_identity_service=peer_identity_service,
            )

            identity_view = service.get_contact_identity_fingerprint_view("bob")

            self.assertIsNotNone(identity_view)
            assert identity_view is not None
            self.assertEqual(identity_view.device_id, "dev-1")

    def test_current_contact_identity_fingerprint_view_uses_latest_identity(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            peer_identity_service = PeerIdentityService(
                logged_in_username="alice",
                peer_identity_store=PeerIdentityStore(Database(Path(tmp_dir) / "peer.db")),
            )
            peer_identity_service.record_new_peer_identity("bob", "dev-1", b"\x01" * 32, b"\x02" * 32)
            peer_identity_service.record_new_peer_identity("bob", "dev-2", b"\x03" * 32, b"\x04" * 32, trust_if_first_seen=False)

            service = MessagingService(
                logged_in_username="alice",
                messaging_protocol=MagicMock(),
                blocking_service=MagicMock(),
                contacts_service=MagicMock(),
                envelope_service=MagicMock(),
                recent_contact_service=MagicMock(),
                peer_identity_service=peer_identity_service,
            )

            identity_view = service.get_latest_contact_identity_fingerprint_view("bob")

            self.assertIsNotNone(identity_view)
            assert identity_view is not None
            self.assertEqual(identity_view.device_id, "dev-2")

    def test_set_self_destruct_timer_requires_contact(self) -> None:
        messaging_protocol = MagicMock()
        envelope_service = MagicMock()
        envelope_service.get_latest_destruct_timer_option.return_value = MessageDestructTimerOption.OFF
        contacts_service = MagicMock()
        contacts_service.is_contact.return_value = False
        blocking_service = MagicMock()
        blocking_service.is_blocked.return_value = False
        recent_contacts = MagicMock()

        service = MessagingService(
            logged_in_username="alice",
            messaging_protocol=messaging_protocol,
            blocking_service=blocking_service,
            contacts_service=contacts_service,
            envelope_service=envelope_service,
            recent_contact_service=recent_contacts,
        )

        timer_update = service.set_self_destruct_timer_option_for_contact(
            "bob",
            MessageDestructTimerOption.ONE_MINUTE,
        )

        self.assertIsNone(timer_update)
        envelope_service.save_envelope.assert_not_called()
        messaging_protocol.send_destruct_timer_update.assert_not_called()

    def test_set_self_destruct_timer_requires_trusted_identity(self) -> None:
        messaging_protocol = MagicMock()
        envelope_service = MagicMock()
        envelope_service.get_latest_destruct_timer_option.return_value = MessageDestructTimerOption.OFF
        contacts_service = MagicMock()
        contacts_service.is_contact.return_value = True
        blocking_service = MagicMock()
        blocking_service.is_blocked.return_value = False
        recent_contacts = MagicMock()
        peer_identity_service = MagicMock()
        peer_identity_service.is_latest_peer_trusted.return_value = False

        service = MessagingService(
            logged_in_username="alice",
            messaging_protocol=messaging_protocol,
            blocking_service=blocking_service,
            contacts_service=contacts_service,
            envelope_service=envelope_service,
            recent_contact_service=recent_contacts,
            peer_identity_service=peer_identity_service,
        )

        timer_update = service.set_self_destruct_timer_option_for_contact(
            "bob",
            MessageDestructTimerOption.ONE_MINUTE,
        )

        self.assertIsNone(timer_update)
        envelope_service.save_envelope.assert_not_called()
        messaging_protocol.send_destruct_timer_update.assert_not_called()

    def test_incoming_destruct_timer_update_ignores_non_contact(self) -> None:
        messaging_protocol = MagicMock()
        envelope_service = MagicMock()
        contacts_service = MagicMock()
        contacts_service.is_contact.return_value = False
        blocking_service = MagicMock()
        blocking_service.is_blocked.return_value = False
        recent_contacts = MagicMock()

        service = MessagingService(
            logged_in_username="alice",
            messaging_protocol=messaging_protocol,
            blocking_service=blocking_service,
            contacts_service=contacts_service,
            envelope_service=envelope_service,
            recent_contact_service=recent_contacts,
        )

        observed_updates: list[tuple[str, DestructTimerUpdateEnvelope]] = []
        service.subscribe_to_message_destruct_timer_updates(
            lambda username, update: observed_updates.append((username, update))
        )
        timer_update = DestructTimerUpdateEnvelope(
            sender="bob",
            receiver="alice",
            sent_at=datetime.now(),
            new_timer=MessageDestructTimerOption.ONE_MINUTE,
        )

        service._handle_incoming_destruct_timer_update("bob", timer_update)

        envelope_service.save_envelope.assert_not_called()
        self.assertEqual(observed_updates, [])

    def test_incoming_destruct_timer_update_ignores_untrusted_identity(self) -> None:
        messaging_protocol = MagicMock()
        envelope_service = MagicMock()
        contacts_service = MagicMock()
        contacts_service.is_contact.return_value = True
        blocking_service = MagicMock()
        blocking_service.is_blocked.return_value = False
        recent_contacts = MagicMock()
        peer_identity_service = MagicMock()
        peer_identity_service.is_latest_peer_trusted.return_value = False

        service = MessagingService(
            logged_in_username="alice",
            messaging_protocol=messaging_protocol,
            blocking_service=blocking_service,
            contacts_service=contacts_service,
            envelope_service=envelope_service,
            recent_contact_service=recent_contacts,
            peer_identity_service=peer_identity_service,
        )

        observed_updates: list[tuple[str, DestructTimerUpdateEnvelope]] = []
        service.subscribe_to_message_destruct_timer_updates(
            lambda username, update: observed_updates.append((username, update))
        )
        timer_update = DestructTimerUpdateEnvelope(
            sender="bob",
            receiver="alice",
            sent_at=datetime.now(),
            new_timer=MessageDestructTimerOption.ONE_MINUTE,
        )

        service._handle_incoming_destruct_timer_update("bob", timer_update)

        envelope_service.save_envelope.assert_not_called()
        self.assertEqual(observed_updates, [])

if __name__ == "__main__":
    unittest.main()
