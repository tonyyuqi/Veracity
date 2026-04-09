"""
Encrypted persistence for Double Ratchet session state.

Each peer conversation has exactly one RatchetState stored as an AES-256-GCM-SIV
sealed JSON blob in SQLite.  The AEAD tag provides integrity — no separate MAC
is needed.  If the blob is corrupted or tampered with, `load()` returns None,
which signals the caller to initiate a session reset via fresh X3DH.

Storage format (inside the sealed blob):
    {
      "dhs_priv": "<hex>", "dhs_pub": "<hex>", "dhr": "<hex> | null",
      "root_key": "<hex>", "ck_send": "<hex> | null", "ck_recv": "<hex> | null",
      "n_send": int, "n_recv": int, "pn": int,
      "skipped": [ {"dh": "<hex>", "n": int, "mk": "<hex>", "ts": float}, ... ],
      "ik_local": "<hex>", "ik_remote": "<hex>", "is_initiator": bool,
    }
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from datetime import datetime, timezone

from crypto.double_ratchet import RatchetState
from crypto.secret_cipher import SecretCipher, SecretError
from storage.database_types import DatabaseBase, RatchetStateRow
from storage.local_database import Database
from storage.secret_key_provider import KeyringKeyProvider

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class RatchetSessionInfo:
    """Everything needed to construct a DoubleRatchetCipher from stored state."""
    state: RatchetState
    ik_local: bytes
    ik_remote: bytes
    is_initiator: bool


class RatchetStateStore:
    _PURPOSE = "ratchet-state"

    def __init__(self, db: Database | None = None, cipher: SecretCipher | None = None) -> None:
        self._db = db or Database()
        self._cipher = cipher or SecretCipher.for_purpose(self._PURPOSE, KeyringKeyProvider().get_root_key())
        self._db.create_tables(DatabaseBase)

    def save(
        self,
        username: str,
        peer_username: str,
        state: RatchetState,
        ik_local: bytes,
        ik_remote: bytes,
        is_initiator: bool,
    ) -> None:
        context = _make_context(username, peer_username)
        blob = _serialize(state, ik_local, ik_remote, is_initiator)
        sealed = self._cipher.seal_text(blob, context=context)
        with self._db.session() as session:
            session.merge(RatchetStateRow(
                username=username,
                peer_username=peer_username,
                state_sealed=sealed,
                updated_at=datetime.now(timezone.utc),
            ))

    def load(self, username: str, peer_username: str) -> RatchetSessionInfo | None:
        with self._db.session() as session:
            row = session.get(RatchetStateRow, (username, peer_username))
        if row is None:
            return None
        try:
            blob = self._cipher.open_text(row.state_sealed, context=_make_context(username, peer_username))
            return _deserialize(blob)
        except (SecretError, KeyError, ValueError, json.JSONDecodeError) as exc:
            logger.warning("Corrupted ratchet state for %s→%s, deleting: %s", username, peer_username, exc)
            self.delete(username, peer_username)
            return None

    def delete(self, username: str, peer_username: str) -> bool:
        with self._db.session() as session:
            row = session.get(RatchetStateRow, (username, peer_username))
            if row is None:
                return False
            session.delete(row)
            return True

    def clear_all_for_user(self, username: str) -> None:
        with self._db.session() as session:
            session.query(RatchetStateRow).filter_by(username=username).delete()

    def exists(self, username: str, peer_username: str) -> bool:
        with self._db.session() as session:
            return session.get(RatchetStateRow, (username, peer_username)) is not None


# ── Serialization helpers ──────────────────────────────────────────

def _make_context(username: str, peer_username: str) -> bytes:
    return f"{username}:ratchet:{peer_username}".encode("utf-8")


def _hex(b: bytes | None) -> str | None:
    return b.hex() if b is not None else None


def _unhex(s: str | None) -> bytes | None:
    return bytes.fromhex(s) if s is not None else None


def _serialize(state: RatchetState, ik_local: bytes, ik_remote: bytes, is_initiator: bool) -> str:
    skipped_list = [
        {"dh": dh_pub.hex(), "n": n, "mk": mk.hex(), "ts": ts}
        for (dh_pub, n), (mk, ts) in state.skipped.items()
    ]
    return json.dumps({
        "dhs_priv": state.dhs_priv.hex(),
        "dhs_pub": state.dhs_pub.hex(),
        "dhr": _hex(state.dhr),
        "root_key": state.root_key.hex(),
        "ck_send": _hex(state.ck_send),
        "ck_recv": _hex(state.ck_recv),
        "n_send": state.n_send,
        "n_recv": state.n_recv,
        "pn": state.pn,
        "skipped": skipped_list,
        "ik_local": ik_local.hex(),
        "ik_remote": ik_remote.hex(),
        "is_initiator": is_initiator,
    }, separators=(",", ":"))


def _deserialize(blob: str) -> RatchetSessionInfo:
    d = json.loads(blob)
    skipped: dict[tuple[bytes, int], tuple[bytes, float]] = {}
    for entry in d["skipped"]:
        key = (bytes.fromhex(entry["dh"]), entry["n"])
        skipped[key] = (bytes.fromhex(entry["mk"]), entry["ts"])
    state = RatchetState(
        dhs_priv=bytes.fromhex(d["dhs_priv"]),
        dhs_pub=bytes.fromhex(d["dhs_pub"]),
        dhr=_unhex(d["dhr"]),
        root_key=bytes.fromhex(d["root_key"]),
        ck_send=_unhex(d["ck_send"]),
        ck_recv=_unhex(d["ck_recv"]),
        n_send=d["n_send"],
        n_recv=d["n_recv"],
        pn=d["pn"],
        skipped=skipped,
    )
    return RatchetSessionInfo(
        state=state,
        ik_local=bytes.fromhex(d["ik_local"]),
        ik_remote=bytes.fromhex(d["ik_remote"]),
        is_initiator=d["is_initiator"],
    )
