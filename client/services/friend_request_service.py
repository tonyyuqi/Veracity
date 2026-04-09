from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Callable
from uuid import uuid4

from models.envelope import (
    AcceptFriendRequestEnvelope,
    CancelFriendRequestEnvelope,
    DeclineFriendRequestEnvelope,
    FriendRequestEnvelope,
    StorageRequiredEnvelope,
)
from models.pending_peer_relationship_state import PendingPeerRelationshipState
from protocol.messaging_protocol import MessagingProtocol
from services.blocking_service import BlockingService
from services.contacts_service import ContactsService
from services.envelope_service import EnvelopeService
from services.recent_contact_service import RecentContactService
from storage.pending_peer_relationship_store import PendingPeerRelationshipStore


@dataclass(frozen=True, slots=True)
class FriendRequestInitiationPermission:
    allowed: bool
    reason: str | None = None


@dataclass(frozen=True, slots=True)
class PendingPeerRelationshipStateUpdate:
    username: str
    new_state: PendingPeerRelationshipState | None


class FriendRequestService:
    def __init__(
        self,
        logged_in_username: str = "",
        messaging_protocol: MessagingProtocol | None = None,
        blocking_service: BlockingService | None = None,
        contacts_service: ContactsService | None = None,
        envelope_service: EnvelopeService | None = None,
        pending_peer_relationship_store: PendingPeerRelationshipStore | None = None,
        recent_contact_service: RecentContactService | None = None,
    ) -> None:
        self._logged_in_username = logged_in_username
        self._messaging_protocol = messaging_protocol or MessagingProtocol(logged_in_username)
        self._blocking_service = blocking_service or BlockingService(logged_in_username=logged_in_username)
        self._envelope_service = envelope_service or EnvelopeService()
        self._pending_peer_relationship_store = pending_peer_relationship_store or PendingPeerRelationshipStore()
        self._contacts_service = contacts_service or ContactsService(
            logged_in_username=logged_in_username,
            protocol=self._messaging_protocol,
            pending_peer_relationship_store=self._pending_peer_relationship_store,
        )
        self._recent_contact_service = recent_contact_service or RecentContactService(logged_in_username=logged_in_username)
        self._incoming_friend_request_callbacks: list[Callable[[str, FriendRequestEnvelope], None]] = []
        self._incoming_accept_friend_request_callbacks: list[Callable[[str, AcceptFriendRequestEnvelope], None]] = []
        self._incoming_decline_friend_request_callbacks: list[Callable[[str, DeclineFriendRequestEnvelope], None]] = []
        self._incoming_cancel_friend_request_callbacks: list[Callable[[str, CancelFriendRequestEnvelope], None]] = []
        self._pending_peer_relationship_state_update_callbacks: list[Callable[[PendingPeerRelationshipStateUpdate], None]] = []
        self._messaging_protocol.subscribe_to_incoming_friend_requests(self._handle_incoming_friend_request)
        self._messaging_protocol.subscribe_to_incoming_accept_friend_requests(self._handle_incoming_accept_friend_request)
        self._messaging_protocol.subscribe_to_incoming_decline_friend_requests(self._handle_incoming_decline_friend_request)
        self._messaging_protocol.subscribe_to_incoming_cancel_friend_requests(self._handle_incoming_cancel_friend_request)

    def should_show_message_request_prompt(self, contact_username: str) -> bool:
        return self.get_pending_message_request_state(contact_username) is not None

    def get_pending_message_request_state(self, contact_username: str) -> PendingPeerRelationshipState | None:
        normalized_username = contact_username.strip()
        if not normalized_username:
            return None
        if self._blocking_service.is_blocked(normalized_username):
            return None
        pending_state = self._pending_peer_relationship_store.get_pending_state(
            self._logged_in_username,
            normalized_username,
        )
        active_request_id = self._pending_peer_relationship_store.get_active_request_id(
            self._logged_in_username,
            normalized_username,
        )
        if not active_request_id:
            return None
        return pending_state

    def has_pending_incoming_friend_request(self, contact_username: str) -> bool:
        return self.get_pending_message_request_state(contact_username) == PendingPeerRelationshipState.RECEIVED

    def get_pending_request_unread_counts(self, usernames: list[str]) -> dict[str, int]:
        counts: dict[str, int] = {}
        for username in usernames:
            normalized_username = username.strip()
            if self.has_pending_incoming_friend_request(normalized_username):
                counts[normalized_username] = 1
        return counts

    def get_friend_request_initiation_permission(self, contact_username: str) -> FriendRequestInitiationPermission:
        normalized_username = contact_username.strip()
        if not normalized_username:
            return FriendRequestInitiationPermission(False)
        pending_state = self._pending_peer_relationship_store.get_pending_state(
            self._logged_in_username,
            normalized_username,
        )
        if pending_state == PendingPeerRelationshipState.RECEIVED:
            return FriendRequestInitiationPermission(
                False,
                "This user has already sent you a friend request. Please handle their request first.",
            )
        if pending_state == PendingPeerRelationshipState.SENT:
            return FriendRequestInitiationPermission(
                False,
                "You have already sent a friend request to this user.",
            )
        return FriendRequestInitiationPermission(True)

    def accept_message_request(self, contact_username: str) -> bool:
        normalized_username = contact_username.strip()
        if not normalized_username:
            return False
        request_id = self._pending_peer_relationship_store.get_active_request_id(
            self._logged_in_username,
            normalized_username,
        )
        if not request_id:
            return False
        acceptance = AcceptFriendRequestEnvelope(
            sender=self._logged_in_username,
            receiver=normalized_username,
            sent_at=datetime.now(),
            request_id=request_id,
        )
        self._contacts_service.add_contact(normalized_username)
        self._pending_peer_relationship_store.clear_pending_relationship(
            self._logged_in_username,
            normalized_username,
        )
        self._envelope_service.save_envelope(self._logged_in_username, acceptance)
        self._notify_pending_peer_relationship_state_updated(normalized_username, None)
        self._messaging_protocol.send_accept_friend_request(normalized_username, acceptance)
        return True

    def decline_message_request(self, contact_username: str) -> bool:
        normalized_username = contact_username.strip()
        if not normalized_username:
            return False
        was_contact = self._is_contact(normalized_username)
        request_id = self._pending_peer_relationship_store.get_active_request_id(
            self._logged_in_username,
            normalized_username,
        ) or ""
        decline = (
            DeclineFriendRequestEnvelope(
                sender=self._logged_in_username,
                receiver=normalized_username,
                sent_at=datetime.now(),
                request_id=request_id,
            )
            if request_id
            else None
        )
        cleared = self._pending_peer_relationship_store.clear_pending_relationship(
            self._logged_in_username,
            normalized_username,
        )
        if not cleared:
            return False
        if was_contact:
            self._contacts_service.remove_contact(normalized_username)
        if decline is not None:
            self._envelope_service.save_envelope(self._logged_in_username, decline)
        self._notify_pending_peer_relationship_state_updated(normalized_username, None)
        if decline is not None:
            self._messaging_protocol.send_decline_friend_request(normalized_username, decline)
        return True

    def cancel_message_request(self, contact_username: str) -> bool:
        normalized_username = contact_username.strip()
        if not normalized_username:
            return False
        if self.get_pending_message_request_state(normalized_username) != PendingPeerRelationshipState.SENT:
            return False
        request_id = self._pending_peer_relationship_store.get_active_request_id(
            self._logged_in_username,
            normalized_username,
        )
        if not request_id:
            return False
        cancel = CancelFriendRequestEnvelope(
            sender=self._logged_in_username,
            receiver=normalized_username,
            sent_at=datetime.now(),
            request_id=request_id,
        )
        cleared = self._pending_peer_relationship_store.clear_pending_relationship(
            self._logged_in_username,
            normalized_username,
        )
        if not cleared:
            return False
        self._envelope_service.save_envelope(self._logged_in_username, cancel)
        self._notify_pending_peer_relationship_state_updated(normalized_username, None)
        self._messaging_protocol.send_cancel_friend_request(normalized_username, cancel)
        return True

    def send_friend_request(self, contact_username: str, intro_message: str) -> FriendRequestEnvelope | None:
        normalized_username = contact_username.strip()
        if not normalized_username or not self._can_send_intro_message(intro_message):
            return None
        if normalized_username == self._logged_in_username:
            return None
        if self._blocking_service.is_blocked(normalized_username):
            return None
        permission = self.get_friend_request_initiation_permission(normalized_username)
        if not permission.allowed:
            return None
        request = FriendRequestEnvelope(
            sender=self._logged_in_username,
            receiver=normalized_username,
            sent_at=datetime.now(),
            request_id=str(uuid4()),
            intro_message=intro_message,
        )
        submitted = self._messaging_protocol.send_friend_request(normalized_username, request)
        if not submitted:
            return None
        self._envelope_service.save_envelope(self._logged_in_username, request)
        self._pending_peer_relationship_store.upsert_pending_relationship(
            self._logged_in_username,
            normalized_username,
            PendingPeerRelationshipState.SENT,
            active_request_id=request.request_id,
        )
        self._notify_pending_peer_relationship_state_updated(normalized_username, PendingPeerRelationshipState.SENT)
        return request

    def subscribe_to_incoming_friend_requests(self, callback: Callable[[str, FriendRequestEnvelope], None]) -> None:
        if callback not in self._incoming_friend_request_callbacks:
            self._incoming_friend_request_callbacks.append(callback)

    def subscribe_to_incoming_accept_friend_requests(
        self,
        callback: Callable[[str, AcceptFriendRequestEnvelope], None],
    ) -> None:
        if callback not in self._incoming_accept_friend_request_callbacks:
            self._incoming_accept_friend_request_callbacks.append(callback)

    def subscribe_to_incoming_decline_friend_requests(
        self,
        callback: Callable[[str, DeclineFriendRequestEnvelope], None],
    ) -> None:
        if callback not in self._incoming_decline_friend_request_callbacks:
            self._incoming_decline_friend_request_callbacks.append(callback)

    def subscribe_to_incoming_cancel_friend_requests(
        self,
        callback: Callable[[str, CancelFriendRequestEnvelope], None],
    ) -> None:
        if callback not in self._incoming_cancel_friend_request_callbacks:
            self._incoming_cancel_friend_request_callbacks.append(callback)

    def subscribe_to_pending_peer_relationship_state_updates(
        self,
        callback: Callable[[PendingPeerRelationshipStateUpdate], None],
    ) -> None:
        if callback not in self._pending_peer_relationship_state_update_callbacks:
            self._pending_peer_relationship_state_update_callbacks.append(callback)

    def _handle_incoming_friend_request(self, username: str, request: FriendRequestEnvelope) -> None:
        normalized_username = self._normalize_username(username)
        if normalized_username is None:
            return
        if self._blocking_service.is_blocked(normalized_username):
            self._send_friend_request_decline(normalized_username, request.request_id)
            return
        if not self._should_store_incoming_friend_request(normalized_username):
            self._send_friend_request_decline(normalized_username, request.request_id)
            return
        self._persist_incoming_envelope(request)
        self._add_recent_contact_if_missing(normalized_username)
        self._mark_incoming_friend_request_received(normalized_username, request.request_id)
        self._notify_incoming_friend_request(normalized_username, request)
        self._notify_pending_peer_relationship_state_updated(normalized_username, PendingPeerRelationshipState.RECEIVED)

    def _handle_incoming_accept_friend_request(self, username: str, acceptance: AcceptFriendRequestEnvelope) -> None:
        normalized_username = self._normalize_username(username)
        if normalized_username is None:
            return
        active_request_id = self._pending_peer_relationship_store.get_active_request_id(
            self._logged_in_username,
            normalized_username,
        )
        if active_request_id and active_request_id != acceptance.request_id:
            return
        self._persist_incoming_envelope(acceptance)
        self._pending_peer_relationship_store.clear_pending_relationship(
            self._logged_in_username,
            normalized_username,
        )
        self._contacts_service.add_contact(normalized_username)
        self._notify_pending_peer_relationship_state_updated(normalized_username, None)
        self._notify_incoming_accept_friend_request(normalized_username, acceptance)

    def _handle_incoming_decline_friend_request(self, username: str, decline: DeclineFriendRequestEnvelope) -> None:
        normalized_username = self._normalize_username(username)
        if normalized_username is None:
            return
        active_request_id = self._pending_peer_relationship_store.get_active_request_id(
            self._logged_in_username,
            normalized_username,
        )
        if active_request_id and active_request_id != decline.request_id:
            return
        self._persist_incoming_envelope(decline)
        self._pending_peer_relationship_store.clear_pending_relationship(
            self._logged_in_username,
            normalized_username,
        )
        self._contacts_service.remove_contact(normalized_username)
        self._notify_pending_peer_relationship_state_updated(normalized_username, None)
        self._notify_incoming_decline_friend_request(normalized_username, decline)

    def _handle_incoming_cancel_friend_request(self, username: str, cancel: CancelFriendRequestEnvelope) -> None:
        normalized_username = self._normalize_username(username)
        if normalized_username is None:
            return
        active_request_id = self._pending_peer_relationship_store.get_active_request_id(
            self._logged_in_username,
            normalized_username,
        )
        if active_request_id and active_request_id != cancel.request_id:
            return
        self._persist_incoming_envelope(cancel)
        self._pending_peer_relationship_store.clear_pending_relationship(
            self._logged_in_username,
            normalized_username,
        )
        self._notify_pending_peer_relationship_state_updated(normalized_username, None)
        self._notify_incoming_cancel_friend_request(normalized_username, cancel)

    def _persist_incoming_envelope(self, envelope: StorageRequiredEnvelope) -> None:
        self._envelope_service.save_envelope(self._logged_in_username, envelope)

    def _add_recent_contact_if_missing(self, username: str) -> None:
        self._recent_contact_service.add_recent_contact_if_missing(username)

    def _send_friend_request_decline(self, username: str, request_id: str) -> None:
        if not request_id:
            return
        self._messaging_protocol.send_decline_friend_request(
            username,
            DeclineFriendRequestEnvelope(
                sender=self._logged_in_username,
                receiver=username,
                sent_at=datetime.now(),
                request_id=request_id,
            ),
        )

    def _normalize_username(self, username: str) -> str | None:
        normalized_username = username.strip()
        return normalized_username or None

    def _is_contact(self, username: str) -> bool:
        return self._contacts_service.is_contact(username)

    def _should_store_incoming_friend_request(self, username: str) -> bool:
        if username == self._logged_in_username:
            return True
        if self._is_contact(username):
            return True
        pending_state = self._pending_peer_relationship_store.get_pending_state(
            self._logged_in_username,
            username,
        )
        return pending_state is None

    def _mark_incoming_friend_request_received(self, username: str, request_id: str) -> None:
        if username == self._logged_in_username:
            return
        self._pending_peer_relationship_store.upsert_pending_relationship(
            self._logged_in_username,
            username,
            PendingPeerRelationshipState.RECEIVED,
            active_request_id=request_id,
        )

    def _notify_incoming_friend_request(self, username: str, request: FriendRequestEnvelope) -> None:
        for callback in list(self._incoming_friend_request_callbacks):
            callback(username, request)

    def _notify_incoming_accept_friend_request(self, username: str, acceptance: AcceptFriendRequestEnvelope) -> None:
        for callback in list(self._incoming_accept_friend_request_callbacks):
            callback(username, acceptance)

    def _notify_incoming_decline_friend_request(self, username: str, decline: DeclineFriendRequestEnvelope) -> None:
        for callback in list(self._incoming_decline_friend_request_callbacks):
            callback(username, decline)

    def _notify_incoming_cancel_friend_request(self, username: str, cancel: CancelFriendRequestEnvelope) -> None:
        for callback in list(self._incoming_cancel_friend_request_callbacks):
            callback(username, cancel)

    def _notify_pending_peer_relationship_state_updated(
        self,
        username: str,
        new_state: PendingPeerRelationshipState | None,
    ) -> None:
        update = PendingPeerRelationshipStateUpdate(username=username, new_state=new_state)
        for callback in list(self._pending_peer_relationship_state_update_callbacks):
            callback(update)

    @staticmethod
    def _can_send_intro_message(message_text: str) -> bool:
        return bool(message_text) and not message_text.isspace()
