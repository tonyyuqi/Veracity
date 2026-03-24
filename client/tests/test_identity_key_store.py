import os
import sys
import tempfile
import unittest
from pathlib import Path

CLIENT_ROOT = Path(__file__).resolve().parents[1]
if str(CLIENT_ROOT) not in sys.path:
    sys.path.insert(0, str(CLIENT_ROOT))

from crypto.secret_cipher import SecretCipher
from storage.database_types import IdentityKeyRow
from storage.identity_key_store import IdentityKeyStore, IdentityKeys
from storage.local_database import Database


class IdentityKeyStoreTests(unittest.TestCase):
    def test_round_trip(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            store = self._make_store(d, b"\x01" * 32)
            keys = self._random_keys()

            store.save("alice", keys)
            loaded = store.get("alice")

            self.assertIsNotNone(loaded)
            self.assertEqual(loaded.device_id, keys.device_id)
            self.assertEqual(loaded.signing_pub, keys.signing_pub)
            self.assertEqual(loaded.signing_priv, keys.signing_priv)
            self.assertEqual(loaded.dh_pub, keys.dh_pub)
            self.assertEqual(loaded.dh_priv, keys.dh_priv)

    def test_upsert_overwrites(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            store = self._make_store(d, b"\x02" * 32)
            first = self._random_keys()
            second = self._random_keys()

            store.save("alice", first)
            store.save("alice", second)
            loaded = store.get("alice")

            self.assertEqual(loaded.device_id, second.device_id)
            self.assertEqual(loaded.signing_priv, second.signing_priv)

    def test_cross_user_isolation(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            store = self._make_store(d, b"\x03" * 32)
            store.save("alice", self._random_keys())
            self.assertIsNone(store.get("bob"))

    def test_delete(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            store = self._make_store(d, b"\x04" * 32)
            store.save("alice", self._random_keys())

            self.assertTrue(store.delete("alice"))
            self.assertIsNone(store.get("alice"))
            self.assertFalse(store.delete("alice"))

    def test_corruption_recovery(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            store = self._make_store(d, b"\x05" * 32)
            store.save("alice", self._random_keys())

            with store._db.session() as session:
                row = session.get(IdentityKeyRow, "alice")
                row.signing_priv_sealed = "v2:AAAA"

            with self.assertLogs("storage.identity_key_store", level="WARNING"):
                self.assertIsNone(store.get("alice"))

            self.assertIsNone(store.get("alice"))

    def test_transplant_signing_to_dh_fails(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            store = self._make_store(d, b"\x06" * 32)
            store.save("alice", self._random_keys())

            with store._db.session() as session:
                row = session.get(IdentityKeyRow, "alice")
                row.dh_priv_sealed = row.signing_priv_sealed

            with self.assertLogs("storage.identity_key_store", level="WARNING"):
                self.assertIsNone(store.get("alice"))

    def test_rejects_wrong_length_key(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            store = self._make_store(d, b"\x07" * 32)
            bad_keys = IdentityKeys(
                device_id="dev-1",
                signing_pub=b"\x00" * 16,
                signing_priv=b"\x00" * 32,
                dh_pub=b"\x00" * 32,
                dh_priv=b"\x00" * 32,
            )
            with self.assertRaises(ValueError):
                store.save("alice", bad_keys)

    def test_rejects_empty_username(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            store = self._make_store(d, b"\x08" * 32)
            with self.assertRaises(ValueError):
                store.save("  ", self._random_keys())
            with self.assertRaises(ValueError):
                store.get("  ")

    @staticmethod
    def _make_store(temp_dir: str, root_key: bytes) -> IdentityKeyStore:
        db = Database(Path(temp_dir) / "identity.db")
        cipher = SecretCipher.for_purpose("identity-key", root_key)
        return IdentityKeyStore(db=db, cipher=cipher)

    @staticmethod
    def _random_keys() -> IdentityKeys:
        return IdentityKeys(
            device_id="dev-" + os.urandom(4).hex(),
            signing_pub=os.urandom(32),
            signing_priv=os.urandom(32),
            dh_pub=os.urandom(32),
            dh_priv=os.urandom(32),
        )


if __name__ == "__main__":
    unittest.main()
