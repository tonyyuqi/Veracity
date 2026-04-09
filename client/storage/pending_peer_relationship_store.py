from __future__ import annotations

from datetime import datetime, timezone

from models.pending_peer_relationship_state import PendingPeerRelationshipState
from storage.database_types import DatabaseBase, PendingPeerRelationshipRow
from storage.local_database import Database


class PendingPeerRelationshipStore:
    def __init__(self, db: Database | None = None) -> None:
        self._db = db or Database()
        self._db.create_tables(DatabaseBase)

    def get_pending_state(self, owner_username: str, peer_username: str) -> PendingPeerRelationshipState | None:
        row = self._get_row(owner_username, peer_username)
        if row is None:
            return None
        return PendingPeerRelationshipState(row.pending_state)

    def get_active_request_id(self, owner_username: str, peer_username: str) -> str | None:
        row = self._get_row(owner_username, peer_username)
        return None if row is None else row.active_request_id

    def list_pending_usernames(self, owner_username: str) -> list[str]:
        normalized_owner = _normalize_non_empty(owner_username, "owner_username")
        with self._db.session() as session:
            rows = (
                session.query(PendingPeerRelationshipRow)
                .filter_by(owner_username=normalized_owner)
                .order_by(
                    PendingPeerRelationshipRow.updated_at.desc(),
                    PendingPeerRelationshipRow.peer_username.asc(),
                )
                .all()
            )
        return [row.peer_username for row in rows]

    def upsert_pending_relationship(
        self,
        owner_username: str,
        peer_username: str,
        state: PendingPeerRelationshipState,
        *,
        active_request_id: str,
    ) -> None:
        normalized_owner = _normalize_non_empty(owner_username, "owner_username")
        normalized_peer = _normalize_non_empty(peer_username, "peer_username")
        normalized_request_id = _normalize_non_empty(active_request_id, "active_request_id")
        now = datetime.now(timezone.utc)
        with self._db.session() as session:
            row = session.get(PendingPeerRelationshipRow, (normalized_owner, normalized_peer))
            if row is None:
                session.add(PendingPeerRelationshipRow(
                    owner_username=normalized_owner,
                    peer_username=normalized_peer,
                    pending_state=state.value,
                    active_request_id=normalized_request_id,
                    updated_at=now,
                ))
                return
            row.pending_state = state.value
            row.active_request_id = normalized_request_id
            row.updated_at = now

    def clear_pending_relationship(self, owner_username: str, peer_username: str) -> bool:
        normalized_owner = _normalize_non_empty(owner_username, "owner_username")
        normalized_peer = _normalize_non_empty(peer_username, "peer_username")
        with self._db.session() as session:
            row = session.get(PendingPeerRelationshipRow, (normalized_owner, normalized_peer))
            if row is None:
                return False
            session.delete(row)
        return True

    def _get_row(self, owner_username: str, peer_username: str) -> PendingPeerRelationshipRow | None:
        normalized_owner = _normalize_non_empty(owner_username, "owner_username")
        normalized_peer = _normalize_non_empty(peer_username, "peer_username")
        with self._db.session() as session:
            return session.get(PendingPeerRelationshipRow, (normalized_owner, normalized_peer))


def _normalize_non_empty(value: str, field_name: str) -> str:
    normalized = value.strip()
    if not normalized:
        raise ValueError(f"{field_name} cannot be empty")
    return normalized
