from __future__ import annotations

from dataclasses import dataclass

from crypto.fingerprint import compute_peer_fingerprint
from storage.peer_identity_store import PeerIdentityRecord, PeerIdentityStore


@dataclass(frozen=True, slots=True)
class PeerIdentityView:
    peer_username: str
    peer_device_id: str
    fingerprint: str
    is_trusted: bool


class PeerIdentityService:
    def __init__(
        self,
        logged_in_username: str = "",
        peer_identity_store: PeerIdentityStore | None = None,
    ) -> None:
        self._logged_in_username = logged_in_username.strip()
        self._store = peer_identity_store or PeerIdentityStore()

    def record_new_peer_identity(
        self,
        peer_username: str,
        peer_device_id: str,
        signing_pub: bytes,
        dh_pub: bytes,
        *,
        trust_if_first_seen: bool = True,
    ) -> PeerIdentityView:
        record = self._store.observe_peer_identity(
            self._logged_in_username,
            peer_username,
            peer_device_id,
            signing_pub,
            dh_pub,
            trust_if_first_seen=trust_if_first_seen,
        )
        return _view_from_record(record)

    def current_peer_identity(self, peer_username: str) -> PeerIdentityView | None:
        if not self._logged_in_username.strip():
            return None
        record = self._store.get_current_peer_identity(self._logged_in_username, peer_username)
        return None if record is None else _view_from_record(record)

    def current_peer_fingerprint(self, peer_username: str) -> str | None:
        current = self.current_peer_identity(peer_username)
        return None if current is None else current.fingerprint

    def last_trusted_peer_identity(self, peer_username: str) -> PeerIdentityView | None:
        if not self._logged_in_username.strip():
            return None
        record = self._store.get_last_trusted_peer_identity(self._logged_in_username, peer_username)
        return None if record is None else _view_from_record(record)

    def last_trusted_peer_fingerprint(self, peer_username: str) -> str | None:
        trusted = self.last_trusted_peer_identity(peer_username)
        return None if trusted is None else trusted.fingerprint

    def is_current_peer_trusted(self, peer_username: str) -> bool:
        current = self.current_peer_identity(peer_username)
        return current is None or current.is_trusted

    def trust_current_peer_identity(self, peer_username: str) -> bool:
        current = self.current_peer_identity(peer_username)
        if current is None:
            return False
        return self.trust_peer_identity(peer_username, current.peer_device_id)

    def trust_peer_identity(self, peer_username: str, peer_device_id: str) -> bool:
        return self._store.trust_peer_identity(
            self._logged_in_username,
            peer_username,
            peer_device_id,
        )


def _view_from_record(record: PeerIdentityRecord) -> PeerIdentityView:
    return PeerIdentityView(
        peer_username=record.peer_username,
        peer_device_id=record.peer_device_id,
        fingerprint=compute_peer_fingerprint(
            record.peer_device_id,
            record.signing_pub,
            record.dh_pub,
        ),
        is_trusted=record.is_trusted,
    )
