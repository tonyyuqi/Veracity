from __future__ import annotations

from collections.abc import Callable

from protocol.messaging_protocol import MessagingProtocol
from storage.contact_store import ContactStore
from storage.pending_peer_relationship_store import PendingPeerRelationshipStore


class ContactsService:
    def __init__(
        self,
        logged_in_username: str = "",
        protocol: MessagingProtocol | None = None,
        contact_store: ContactStore | None = None,
        pending_peer_relationship_store: PendingPeerRelationshipStore | None = None,
    ) -> None:
        self._logged_in_username = logged_in_username
        self._protocol = protocol or MessagingProtocol(logged_in_username)
        self._contact_store = contact_store or ContactStore()
        self._pending_peer_relationship_store = pending_peer_relationship_store or PendingPeerRelationshipStore()
        self._contact_update_callbacks: list[Callable[[], None]] = []

    @property
    def protocol(self) -> MessagingProtocol:
        return self._protocol

    @property
    def contact_store(self) -> ContactStore:
        return self._contact_store

    @property
    def pending_peer_relationship_store(self) -> PendingPeerRelationshipStore:
        return self._pending_peer_relationship_store

    def get_friend_requests(self) -> list[str]:
        return self._protocol.get_friend_requests()

    def get_contact_usernames(self) -> list[str]:
        return list(self._contact_store.all_contact_usernames(self._logged_in_username))

    def add_contact(self, username: str) -> bool:
        normalized_username = username.strip()
        if not normalized_username or self._contact_store.is_contact(self._logged_in_username, normalized_username):
            return False
        self._contact_store.upsert_contact(self._logged_in_username, normalized_username)
        self._notify_contact_list_updated()
        return True

    def remove_contact(self, username: str) -> bool:
        normalized_username = username.strip()
        if not normalized_username:
            return False
        removed = self._contact_store.remove_contact(self._logged_in_username, normalized_username)
        if removed:
            self._pending_peer_relationship_store.clear_pending_relationship(self._logged_in_username, normalized_username)
            self._notify_contact_list_updated()
        return removed

    def is_contact(self, username: str) -> bool:
        normalized_username = username.strip()
        if not normalized_username:
            return False
        return self._contact_store.is_contact(self._logged_in_username, normalized_username)

    def subscribe_to_contact_list_updates(self, callback: Callable[[], None]) -> None:
        if callback not in self._contact_update_callbacks:
            self._contact_update_callbacks.append(callback)

    def _notify_contact_list_updated(self) -> None:
        for callback in list(self._contact_update_callbacks):
            callback()
