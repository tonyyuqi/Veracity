from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

from storage.database_types import DatabaseBase, PeerIdentityRow
from storage.local_database import Database


@dataclass(frozen=True, slots=True)
class PeerIdentityRecord:
    username: str
    peer_username: str
    peer_device_id: str
    signing_pub: bytes
    dh_pub: bytes
    is_trusted: bool
    first_seen_at: datetime
    last_seen_at: datetime


class PeerIdentityStore:
    def __init__(self, db: Database | None = None) -> None:
        self._db = db or Database()
        self._db.create_tables(DatabaseBase)

    def observe_peer_identity(
        self,
        username: str,
        peer_username: str,
        peer_device_id: str,
        signing_pub: bytes,
        dh_pub: bytes,
        *,
        trust_if_first_seen: bool = True,
    ) -> PeerIdentityRecord:
        normalized_username = _normalize_non_empty(username, "username")
        normalized_peer_username = _normalize_non_empty(peer_username, "peer_username")
        normalized_peer_device_id = _normalize_non_empty(peer_device_id, "peer_device_id")
        now = datetime.now(timezone.utc)

        with self._db.session() as session:
            row = session.get(
                PeerIdentityRow,
                (normalized_username, normalized_peer_username, normalized_peer_device_id),
            )
            if row is not None:
                row.signing_pub = signing_pub
                row.dh_pub = dh_pub
                row.last_seen_at = now
                return _record_from_row(row)

            existing_rows = (
                session.query(PeerIdentityRow)
                .filter_by(username=normalized_username, peer_username=normalized_peer_username)
                .all()
            )
            is_first_identity = not existing_rows
            row = PeerIdentityRow(
                username=normalized_username,
                peer_username=normalized_peer_username,
                peer_device_id=normalized_peer_device_id,
                signing_pub=signing_pub,
                dh_pub=dh_pub,
                is_trusted=is_first_identity and trust_if_first_seen,
                first_seen_at=now,
                last_seen_at=now,
            )
            session.add(row)
            return _record_from_row(row)

    def get_current_peer_identity(self, username: str, peer_username: str) -> PeerIdentityRecord | None:
        normalized_username = _normalize_non_empty(username, "username")
        normalized_peer_username = _normalize_non_empty(peer_username, "peer_username")
        with self._db.session() as session:
            row = (
                session.query(PeerIdentityRow)
                .filter_by(username=normalized_username, peer_username=normalized_peer_username)
                .order_by(PeerIdentityRow.last_seen_at.desc(), PeerIdentityRow.first_seen_at.desc())
                .first()
            )
        return None if row is None else _record_from_row(row)

    def get_last_trusted_peer_identity(self, username: str, peer_username: str) -> PeerIdentityRecord | None:
        normalized_username = _normalize_non_empty(username, "username")
        normalized_peer_username = _normalize_non_empty(peer_username, "peer_username")
        with self._db.session() as session:
            row = (
                session.query(PeerIdentityRow)
                .filter_by(
                    username=normalized_username,
                    peer_username=normalized_peer_username,
                    is_trusted=True,
                )
                .order_by(PeerIdentityRow.last_seen_at.desc(), PeerIdentityRow.first_seen_at.desc())
                .first()
            )
        return None if row is None else _record_from_row(row)

    def trust_peer_identity(self, username: str, peer_username: str, peer_device_id: str) -> bool:
        normalized_username = _normalize_non_empty(username, "username")
        normalized_peer_username = _normalize_non_empty(peer_username, "peer_username")
        normalized_peer_device_id = _normalize_non_empty(peer_device_id, "peer_device_id")
        with self._db.session() as session:
            row = session.get(
                PeerIdentityRow,
                (normalized_username, normalized_peer_username, normalized_peer_device_id),
            )
            if row is None:
                return False
            row.is_trusted = True
            return True


def _record_from_row(row: PeerIdentityRow) -> PeerIdentityRecord:
    return PeerIdentityRecord(
        username=row.username,
        peer_username=row.peer_username,
        peer_device_id=row.peer_device_id,
        signing_pub=row.signing_pub,
        dh_pub=row.dh_pub,
        is_trusted=row.is_trusted,
        first_seen_at=row.first_seen_at,
        last_seen_at=row.last_seen_at,
    )


def _normalize_non_empty(value: str, field_name: str) -> str:
    normalized = value.strip()
    if not normalized:
        raise ValueError(f"{field_name} cannot be empty")
    return normalized
