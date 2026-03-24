import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

CLIENT_ROOT = Path(__file__).resolve().parents[1]
if str(CLIENT_ROOT) not in sys.path:
    sys.path.insert(0, str(CLIENT_ROOT))

from crypto.secret_cipher import SecretCipher
from storage.database_types import OneTimePreKeyRow, SignedPreKeyRow
from storage.local_database import Database
from storage.prekey_store import PreKeyStore, RawKeyPair, SignedPreKeyInfo


class PreKeyStoreTests(unittest.TestCase):
    # --- Signed prekeys ---

    def test_signed_prekey_round_trip(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            store = self._make_store(d)
            prekey = self._random_prekey()
            exp = self._future()

            store.save_signed_prekey("alice", prekey, exp)
            priv = store.get_signed_prekey_private("alice", prekey.prekey_id)

            self.assertEqual(priv, prekey.private_key)

    def test_is_current_auto_management(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            store = self._make_store(d)
            pk1 = self._random_prekey()
            pk2 = self._random_prekey()
            pk3 = self._random_prekey()
            exp = self._future()

            store.save_signed_prekey("alice", pk1, exp)
            store.save_signed_prekey("alice", pk2, exp)
            store.save_signed_prekey("alice", pk3, exp)

            info = store.get_current_signed_prekey("alice")
            self.assertIsNotNone(info)
            self.assertEqual(info.prekey_id, pk3.prekey_id)

            with store._db.session() as session:
                rows = session.query(SignedPreKeyRow).filter_by(username="alice").all()
                current_rows = [r for r in rows if r.is_current]
                self.assertEqual(len(current_rows), 1)
                self.assertEqual(current_rows[0].prekey_id, pk3.prekey_id)

    def test_get_current_signed_prekey_returns_info(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            store = self._make_store(d)
            prekey = self._random_prekey()
            exp = self._future()

            store.save_signed_prekey("alice", prekey, exp)
            info = store.get_current_signed_prekey("alice")

            self.assertIsInstance(info, SignedPreKeyInfo)
            self.assertEqual(info.prekey_id, prekey.prekey_id)
            self.assertEqual(info.public_key, prekey.public_key)
            self.assertEqual(info.expires_at, exp)

    def test_get_current_signed_prekey_none_when_empty(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            store = self._make_store(d)
            self.assertIsNone(store.get_current_signed_prekey("alice"))

    # --- One-time prekeys ---

    def test_otp_round_trip(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            store = self._make_store(d)
            prekeys = [self._random_prekey() for _ in range(5)]

            count = store.save_onetime_prekeys("alice", prekeys)
            self.assertEqual(count, 5)

            priv = store.consume_onetime_prekey("alice", prekeys[2].prekey_id)
            self.assertEqual(priv, prekeys[2].private_key)

    def test_otp_double_consume(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            store = self._make_store(d)
            prekey = self._random_prekey()
            store.save_onetime_prekeys("alice", [prekey])

            self.assertIsNotNone(store.consume_onetime_prekey("alice", prekey.prekey_id))
            self.assertIsNone(store.consume_onetime_prekey("alice", prekey.prekey_id))

    def test_count_onetime_prekeys(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            store = self._make_store(d)
            prekeys = [self._random_prekey() for _ in range(3)]
            store.save_onetime_prekeys("alice", prekeys)

            self.assertEqual(store.count_onetime_prekeys("alice"), 3)
            store.consume_onetime_prekey("alice", prekeys[0].prekey_id)
            self.assertEqual(store.count_onetime_prekeys("alice"), 2)

    def test_batch_rejects_duplicate_ids(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            store = self._make_store(d)
            pk = self._random_prekey()
            duplicate = RawKeyPair(pk.prekey_id, os.urandom(32), os.urandom(32))

            with self.assertRaises(ValueError, msg="prekey ids must be distinct"):
                store.save_onetime_prekeys("alice", [pk, duplicate])

    def test_batch_rejects_duplicate_public_keys(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            store = self._make_store(d)
            shared_pub = os.urandom(32)
            pk1 = RawKeyPair("id-1", shared_pub, os.urandom(32))
            pk2 = RawKeyPair("id-2", shared_pub, os.urandom(32))

            with self.assertRaises(ValueError, msg="prekey public keys must be distinct"):
                store.save_onetime_prekeys("alice", [pk1, pk2])

    # --- Lifecycle ---

    def test_clear_all(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            store = self._make_store(d)
            store.save_signed_prekey("alice", self._random_prekey(), self._future())
            store.save_onetime_prekeys("alice", [self._random_prekey() for _ in range(3)])

            store.clear_all("alice")

            self.assertIsNone(store.get_current_signed_prekey("alice"))
            self.assertEqual(store.count_onetime_prekeys("alice"), 0)

    def test_cross_user_isolation(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            store = self._make_store(d)
            alice_pk = self._random_prekey()
            store.save_signed_prekey("alice", alice_pk, self._future())
            store.save_onetime_prekeys("alice", [self._random_prekey()])

            self.assertIsNone(store.get_signed_prekey_private("bob", alice_pk.prekey_id))
            self.assertIsNone(store.get_current_signed_prekey("bob"))
            self.assertEqual(store.count_onetime_prekeys("bob"), 0)

    # --- Helpers ---

    @staticmethod
    def _make_store(temp_dir: str) -> PreKeyStore:
        root_key = b"\xaa" * 32
        db = Database(Path(temp_dir) / "prekeys.db")
        return PreKeyStore(
            db=db,
            signed_cipher=SecretCipher.for_purpose("signed-prekey", root_key),
            onetime_cipher=SecretCipher.for_purpose("onetime-prekey", root_key),
        )

    @staticmethod
    def _random_prekey() -> RawKeyPair:
        return RawKeyPair(
            prekey_id=os.urandom(16).hex(),
            public_key=os.urandom(32),
            private_key=os.urandom(32),
        )

    @staticmethod
    def _future() -> datetime:
        return datetime.now(timezone.utc) + timedelta(days=30)


if __name__ == "__main__":
    unittest.main()
