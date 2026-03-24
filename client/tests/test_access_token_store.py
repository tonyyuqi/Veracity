import sys
import tempfile
import unittest
from pathlib import Path

CLIENT_ROOT = Path(__file__).resolve().parents[1]
if str(CLIENT_ROOT) not in sys.path:
    sys.path.insert(0, str(CLIENT_ROOT))

from crypto.secret_cipher import SecretCipher
from storage.access_token_store import AccessTokenStore
from storage.database_types import AccessTokenRow
from storage.local_database import Database


class AccessTokenStoreTests(unittest.TestCase):
    def test_save_read_update_and_delete_access_token(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            store = self._make_store(temp_dir, b"\x06" * 32)

            store.save_access_token("alice", "first-token")
            self.assertEqual(store.get_access_token("alice"), "first-token")

            store.save_access_token("alice", "second-token")
            self.assertEqual(store.get_access_token("alice"), "second-token")

            self.assertTrue(store.delete_access_token("alice"))
            self.assertIsNone(store.get_access_token("alice"))

    def test_last_login_state_round_trip(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            store = self._make_store(temp_dir, b"\x07" * 32)

            store.set_last_login_username("alice")
            self.assertEqual(store.get_last_login_username(), "alice")

            self.assertTrue(store.clear_last_login_username())
            self.assertIsNone(store.get_last_login_username())

    def test_unreadable_token_is_deleted(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            first_store = self._make_store(temp_dir, b"\x08" * 32)
            second_store = self._make_store(temp_dir, b"\x09" * 32)
            first_store.save_access_token("alice", "token")

            with self.assertLogs("storage.access_token_store", level="WARNING") as captured:
                remembered_token = second_store.get_access_token("alice")

            self.assertIsNone(remembered_token)
            self.assertIsNone(second_store.get_access_token("alice"))
            self.assertIn("Discarding unreadable stored access token", captured.output[0])

    def test_token_not_transplantable_across_users(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            store = self._make_store(temp_dir, b"\x0a" * 32)
            store.save_access_token("alice", "alice-token")
            store.save_access_token("bob", "bob-token")

            # Transplant alice's sealed blob into bob's row via raw DB access
            with store._db.session() as session:
                alice_row = session.get(AccessTokenRow, "alice")
                bob_row = session.get(AccessTokenRow, "bob")
                bob_row.token_b64 = alice_row.token_b64

            # Bob's token should be unreadable — AAD mismatch
            with self.assertLogs("storage.access_token_store", level="WARNING"):
                self.assertIsNone(store.get_access_token("bob"))

    @staticmethod
    def _make_store(temp_dir: str, root_key: bytes) -> AccessTokenStore:
        db = Database(Path(temp_dir) / "tokens.db")
        cipher = SecretCipher.for_purpose("access-token", root_key)
        return AccessTokenStore(db=db, cipher=cipher)


if __name__ == "__main__":
    unittest.main()
