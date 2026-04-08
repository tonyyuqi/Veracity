from __future__ import annotations

from datetime import datetime, timezone

from models.peer_relationship_state import PeerRelationshipState
from storage.database_types import DatabaseBase, PeerRelationshipRow
from storage.local_database import Database


class PeerRelationshipStore:
    def __init__(self, db: Database | None = None) -> None:
        self._db = db or Database()
        self._db.create_tables(DatabaseBase)

    def get_relationship_state(self, owner_username: str, peer_username: str) -> PeerRelationshipState | None:
        row = self._get_row(owner_username, peer_username)
        if row is None:
            return None
        return PeerRelationshipState(row.relationship_state)

    def get_active_request_id(self, owner_username: str, peer_username: str) -> str | None:
        row = self._get_row(owner_username, peer_username)
        return None if row is None else row.active_request_id

    def set_relationship_state(
        self,
        owner_username: str,
        peer_username: str,
        state: PeerRelationshipState,
        *,
        active_request_id: str | None = None,
    ) -> None:
        normalized_owner = _normalize_non_empty(owner_username, "owner_username")
        normalized_peer = _normalize_non_empty(peer_username, "peer_username")
        now = datetime.now(timezone.utc)
        with self._db.session() as session:
            row = session.get(PeerRelationshipRow, (normalized_owner, normalized_peer))
            if row is None:
                session.add(PeerRelationshipRow(
                    owner_username=normalized_owner,
                    peer_username=normalized_peer,
                    relationship_state=state.value,
                    active_request_id=active_request_id,
                    updated_at=now,
                ))
                return
            row.relationship_state = state.value
            row.active_request_id = active_request_id
            row.updated_at = now

    def clear_relationship(self, owner_username: str, peer_username: str) -> bool:
        normalized_owner = _normalize_non_empty(owner_username, "owner_username")
        normalized_peer = _normalize_non_empty(peer_username, "peer_username")
        with self._db.session() as session:
            row = session.get(PeerRelationshipRow, (normalized_owner, normalized_peer))
            if row is None:
                return False
            session.delete(row)
        return True

    def is_accepted(self, owner_username: str, peer_username: str) -> bool:
        return self.get_relationship_state(owner_username, peer_username) == PeerRelationshipState.ACCEPTED

    def _get_row(self, owner_username: str, peer_username: str) -> PeerRelationshipRow | None:
        normalized_owner = _normalize_non_empty(owner_username, "owner_username")
        normalized_peer = _normalize_non_empty(peer_username, "peer_username")
        with self._db.session() as session:
            return session.get(PeerRelationshipRow, (normalized_owner, normalized_peer))


def _normalize_non_empty(value: str, field_name: str) -> str:
    normalized = value.strip()
    if not normalized:
        raise ValueError(f"{field_name} cannot be empty")
    return normalized
