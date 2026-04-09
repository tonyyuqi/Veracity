import sys
import tempfile
import unittest
from pathlib import Path

CLIENT_ROOT = Path(__file__).resolve().parents[1]
if str(CLIENT_ROOT) not in sys.path:
    sys.path.insert(0, str(CLIENT_ROOT))

from services.peer_identity_service import PeerIdentityService
from storage.local_database import Database
from storage.peer_identity_store import PeerIdentityStore


class PeerIdentityStoreTests(unittest.TestCase):
    def test_first_seen_identity_is_trusted_and_new_device_is_not(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            database = Database(Path(tmp_dir) / "peer-identities.db")
            store = PeerIdentityStore(database)
            service = PeerIdentityService(
                logged_in_username="alice",
                peer_identity_store=store,
            )

            first_identity = service.record_new_peer_identity("bob", "dev-1", b"\x01" * 32, b"\x02" * 32)
            second_identity = service.record_new_peer_identity("bob", "dev-2", b"\x03" * 32, b"\x04" * 32)

            self.assertTrue(first_identity.is_trusted)
            self.assertFalse(second_identity.is_trusted)
            self.assertEqual(service.current_peer_identity("bob").peer_device_id, "dev-2")
            self.assertFalse(service.is_current_peer_trusted("bob"))
            self.assertTrue(service.current_peer_fingerprint("bob"))

    def test_last_trusted_peer_identity_keeps_previous_trusted_device(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            database = Database(Path(tmp_dir) / "peer-identities.db")
            store = PeerIdentityStore(database)
            service = PeerIdentityService(
                logged_in_username="alice",
                peer_identity_store=store,
            )

            service.record_new_peer_identity("bob", "dev-1", b"\x01" * 32, b"\x02" * 32)
            service.record_new_peer_identity("bob", "dev-2", b"\x03" * 32, b"\x04" * 32, trust_if_first_seen=False)

            last_trusted_identity = service.last_trusted_peer_identity("bob")

            self.assertIsNotNone(last_trusted_identity)
            self.assertEqual(last_trusted_identity.peer_device_id, "dev-1")
            self.assertTrue(last_trusted_identity.is_trusted)


if __name__ == "__main__":
    unittest.main()
