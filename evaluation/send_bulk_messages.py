#!/usr/bin/env python3
"""Send large batches of real encrypted messages through the client stack."""

from __future__ import annotations

import argparse
import sys
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Sequence
from uuid import uuid4

REPO_ROOT = Path(__file__).resolve().parents[2]
CLIENT_ROOT = REPO_ROOT / "client"
for import_root in (REPO_ROOT, CLIENT_ROOT):
    if str(import_root) not in sys.path:
        sys.path.insert(0, str(import_root))

from models.chat_message_status import ChatMessageStatus
from models.envelope import ChatMessageEnvelope
from protocol.messaging_protocol import MessagingProtocol
from services.auth_service import AuthService
from storage.database_types import DatabaseBase, UnackedX3DHInitRow
from storage.local_database import Database
from storage.ratchet_state_store import RatchetStateStore
from storage.session_key_store import SessionKeyStore


@dataclass(frozen=True, slots=True)
class PeerSessionState:
    shared_key_present: bool
    ratchet_present: bool
    unacked_init_present: bool

    @property
    def summary(self) -> str:
        if self.unacked_init_present:
            return "awaiting peer confirmation; outbound packets will still carry X3DH init metadata"
        if self.shared_key_present or self.ratchet_present:
            return "steady-state capable; outbound packets should be plain message_packet traffic"
        return "no local session state; first outbound packet will initiate X3DH"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "recipient",
        nargs="?",
        default="tonyx",
        help="Username to send to. Defaults to 'tonyx'.",
    )
    parser.add_argument("--count", type=int, required=True, help="Number of messages to send.")
    parser.add_argument(
        "--mode",
        choices=("fixed", "counter", "length-sweep"),
        default="fixed",
        help="Message generation mode.",
    )
    parser.add_argument("--text", default="fixed-message", help="Base text for fixed/counter modes.")
    parser.add_argument(
        "--lengths",
        default="1,79,80,81,159,160,161",
        help="Comma-separated lengths for length-sweep mode.",
    )
    parser.add_argument("--delay-ms", type=float, default=0.0, help="Delay between sends.")
    parser.add_argument("--progress-every", type=int, default=100, help="Progress log interval.")
    parser.add_argument("--username", default="", help="Username to use if session restore fails.")
    parser.add_argument("--password", default="", help="Password to use if session restore fails.")
    parser.add_argument("--otp", default="", help="OTP code to use if session restore fails.")
    parser.add_argument(
        "--reset-peer-session",
        action="store_true",
        help="Delete local X3DH/ratchet state for this peer before sending.",
    )
    args = parser.parse_args()

    recipient = args.recipient.strip()
    if not recipient:
        raise SystemExit("recipient cannot be empty")
    if args.count <= 0:
        raise SystemExit("--count must be positive")

    auth_service = AuthService()
    username = _restore_or_login(auth_service, args.username.strip(), args.password, args.otp)
    ready, ready_message = auth_service.ensure_active_device_session()
    if not ready:
        raise SystemExit(f"active device session unavailable: {ready_message}")

    if args.reset_peer_session:
        _reset_peer_session_state(username, recipient)
        print(f"Reset local session state for {username} -> {recipient}")

    session_state_before = inspect_peer_session_state(username, recipient)
    print(f"Peer session state before send: {session_state_before.summary}")

    protocol = MessagingProtocol(logged_in_username=username)
    delay_seconds = max(args.delay_ms, 0.0) / 1000.0
    lengths = _parse_lengths(args.lengths)

    sent = 0
    failures = 0
    started_at = time.monotonic()
    for index in range(args.count):
        message_text = build_message_text(
            mode=args.mode,
            index=index,
            base_text=args.text,
            lengths=lengths,
        )
        envelope = ChatMessageEnvelope(
            sender=username,
            receiver=recipient,
            msg_id=str(uuid4()),
            sent_at=datetime.now(),
            message_text=message_text,
            ttl=None,
            expire_at=None,
            status=ChatMessageStatus.SENT,
        )
        try:
            result = protocol.send_message(recipient, envelope)
        except Exception as exc:
            failures += 1
            print(f"[{index + 1}/{args.count}] send failed with exception: {exc}")
            break
        if result.submitted:
            sent += 1
        else:
            failures += 1
            print(f"[{index + 1}/{args.count}] send was not submitted")
            break

        if (index + 1) % max(args.progress_every, 1) == 0 or index + 1 == args.count:
            print(f"Progress: {index + 1}/{args.count} sent={sent} failures={failures}")
        if delay_seconds > 0:
            time.sleep(delay_seconds)

    elapsed = time.monotonic() - started_at
    session_state_after = inspect_peer_session_state(username, recipient)
    print(f"Completed in {elapsed:.2f}s")
    print(f"Summary: sent={sent} failures={failures}")
    print(f"Peer session state after send: {session_state_after.summary}")
    return 0 if failures == 0 else 1


def _restore_or_login(auth_service: AuthService, username: str, password: str, otp: str) -> str:
    restored, restored_message = auth_service.restore_session()
    if restored:
        restored_username = auth_service.logged_in_username
        if username and restored_username != username:
            raise SystemExit(
                f"restored session is for {restored_username}, but --username requested {username}; "
                "clear the local session or omit --username"
            )
        print(restored_message)
        return restored_username

    if not (username and password and otp):
        raise SystemExit(
            "no restorable session found. Provide --username, --password, and --otp, "
            "or log in once through the GUI first."
        )
    success, message = auth_service.login(username, password, otp)
    if not success:
        raise SystemExit(f"login failed: {message}")
    print(message)
    return auth_service.logged_in_username


def build_message_text(
    *,
    mode: str,
    index: int,
    base_text: str,
    lengths: Sequence[int],
) -> str:
    if mode == "fixed":
        return base_text
    if mode == "counter":
        return f"{base_text}-{index:06d}"
    if not lengths:
        raise ValueError("length-sweep mode requires at least one target length")
    target_length = lengths[index % len(lengths)]
    return _deterministic_text(target_length, seed=index)


def inspect_peer_session_state(username: str, peer_username: str) -> PeerSessionState:
    shared_key_store = SessionKeyStore()
    ratchet_store = RatchetStateStore()
    db = Database()
    db.create_tables(DatabaseBase)
    with db.session() as session:
        unacked = session.get(UnackedX3DHInitRow, (username, peer_username)) is not None
    return PeerSessionState(
        shared_key_present=shared_key_store.get_shared_key(username, peer_username) is not None,
        ratchet_present=ratchet_store.exists(username, peer_username),
        unacked_init_present=unacked,
    )


def _reset_peer_session_state(username: str, peer_username: str) -> None:
    shared_key_store = SessionKeyStore()
    ratchet_store = RatchetStateStore()
    shared_key_store.delete_shared_key(username, peer_username)
    ratchet_store.delete(username, peer_username)
    db = Database()
    db.create_tables(DatabaseBase)
    with db.session() as session:
        row = session.get(UnackedX3DHInitRow, (username, peer_username))
        if row is not None:
            session.delete(row)


def _parse_lengths(raw_lengths: str) -> list[int]:
    lengths: list[int] = []
    for part in raw_lengths.split(","):
        normalized = part.strip()
        if not normalized:
            continue
        value = int(normalized)
        if value <= 0:
            raise ValueError("message lengths must be positive")
        lengths.append(value)
    return lengths


def _deterministic_text(target_length: int, *, seed: int) -> str:
    alphabet = "abcdefghijklmnopqrstuvwxyz0123456789"
    chars = [alphabet[(seed + index) % len(alphabet)] for index in range(target_length)]
    return "".join(chars)


if __name__ == "__main__":
    raise SystemExit(main())
