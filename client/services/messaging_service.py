"""
Outbound (many-to-one: four trigger sites converge into one encrypted pipe)
---------------------------------------------------------------------------

  MessagingService                     MessagingProtocol        SecureMessagingProtocol
  ─────────────────                    ─────────────────        ──────────────────────
  send_message_to_contact ─→ ChatMsg ─┐
  set_self_destruct_timer ─→ Timer   ─┤  _send_base_envelope   send_envelope
  mark_visible_as_read    ─→ ReadAck ─┤  ──────────────────→   ─────────────→  encrypt
  _send_message_rejection ─→ Reject  ─┘                                        + send

  All four envelope types serialize to JSON, encrypt uniformly, and leave
  over a single network call.  SecureMessagingProtocol never inspects the
  envelope contents — it is opaque bytes in, opaque bytes out.

Inbound (one-to-many: one decrypted stream fans out by envelope type)
----------------------------------------------------------------------

  Network → SecureMessagingProtocol → MessagingProtocol → MessagingService
            decrypt + deserialize     isinstance dispatch  _handle_incoming_*
                                        │
                              ┌─────────┼──────────┬──────────────┐
                              ▼         ▼          ▼              ▼
                          ChatMsg    ReadAck     Timer         Reject
"""
from datetime import datetime, timedelta
from dataclasses import dataclass
from typing import Callable
from uuid import uuid4

from configs import Configs
from models.chat_message_status import ChatMessageStatus
from models.envelope import (
    BaseEnvelope,
    ChatMessageEnvelope,
    DestructTimerUpdateEnvelope,
    MessageRejectedEnvelope,
    ReadAckEnvelope,
    TimestampEnvelope,
    StorageRequiredEnvelope,
)
from models.message_destruct_timer_option import MessageDestructTimerOption
from models.peer_relationship_state import PeerRelationshipState
from protocol.messaging_protocol import MessagingProtocol
from services.blocking_service import BlockingService
from storage.contact_store import ContactStore
from storage.envelope_store import EnvelopeStore, StorageRequiredEnvelopeEntryPage
from storage.peer_relationship_store import PeerRelationshipStore
from storage.recent_contact_store import RecentContactStore


@dataclass(frozen=True, slots=True)
class ChatHistoryPage:
    messages: list[StorageRequiredEnvelope]
    has_more: bool
    next_before_timeline_id: int | None


@dataclass(frozen=True, slots=True)
class MessageSendingPermission:
    allowed: bool
    reason: str | None = None


class MessagingService:
    def __init__(
        self,
        logged_in_username: str = "",
        messaging_protocol: MessagingProtocol | None = None,
        blocking_service: BlockingService | None = None,
        envelope_store: EnvelopeStore | None = None,
        recent_contact_store: RecentContactStore | None = None,
        contact_store: ContactStore | None = None,
        peer_relationship_store: PeerRelationshipStore | None = None,
    ) -> None:
        self._logged_in_username = logged_in_username
        self._messaging_protocol = messaging_protocol or MessagingProtocol(logged_in_username)
        self._blocking_service = blocking_service or BlockingService(logged_in_username=logged_in_username)
        self._envelope_store = envelope_store or EnvelopeStore()
        self._recent_contact_store = recent_contact_store or RecentContactStore()
        self._contact_store = contact_store or ContactStore()
        self._peer_relationship_store = peer_relationship_store or PeerRelationshipStore()
        self._recent_contact_usernames: set[str] = set()
        self._incoming_message_callbacks: list[Callable[[str, ChatMessageEnvelope], None]] = []
        self._incoming_message_rejection_callbacks: list[Callable[[str, MessageRejectedEnvelope], None]] = []
        self._message_status_callbacks: list[Callable[[str, ChatMessageStatus], None]] = []
        self._destruct_timer_update_callbacks: list[Callable[[str, MessageDestructTimerOption], None]] = []
        self._messaging_protocol.subscribe_to_incoming_messages(self._handle_incoming_message)
        self._messaging_protocol.subscribe_to_incoming_destruct_timer_updates(self._handle_incoming_destruct_timer_update)
        self._messaging_protocol.subscribe_to_incoming_read_acks(self._handle_incoming_read_ack)
        self._messaging_protocol.subscribe_to_incoming_message_rejections(self._handle_incoming_message_rejected)
        self._messaging_protocol.subscribe_to_incoming_message_status_updates(self._handle_incoming_message_status_update)

    # MARK: controller layer query interfaces

    def retrieve_all_recent_contact_usernames(self) -> None:
        self._recent_contact_usernames = self._recent_contact_store.all_recent_contact_usernames(self._logged_in_username)

    def get_recent_contact_usernames(self, filter_text: str = "") -> set[str]:
        if not filter_text:
            return set(self._recent_contact_usernames)
        else:
            return {
                username
                for username in self._recent_contact_usernames
                if filter_text.lower() in username.lower()
            }

    def get_contacts_unread_counts(self, contact_usernames: list[str]) -> dict[str, int]:
        if not contact_usernames:
            return {}
        return self._envelope_store.get_contacts_unread_counts(self._logged_in_username, contact_usernames)

    def has_recent_chat(self, username: str) -> bool:
        return username.strip() in self._recent_contact_usernames

    def can_send_message(self, message_text: str) -> bool:
        return bool(message_text) and not message_text.isspace()

    def get_message_sending_permission(self, contact_username: str) -> MessageSendingPermission:
        normalized_username = contact_username.strip()
        if not normalized_username:
            return MessageSendingPermission(False, "Select a chat to send a message.")
        if self._blocking_service.is_blocked(normalized_username):
            return MessageSendingPermission(False, "You cannot send messages to blocked contacts.")
        if normalized_username == self._logged_in_username:
            return MessageSendingPermission(True)
        if self._is_contact_or_accepted(normalized_username):
            return MessageSendingPermission(True)

        relationship_state = self._peer_relationship_store.get_relationship_state(
            self._logged_in_username,
            normalized_username,
        )
        if relationship_state in {None, PeerRelationshipState.NONE}:
            return MessageSendingPermission(True)
        if relationship_state == PeerRelationshipState.REQUEST_SENT:
            return MessageSendingPermission(False, "You can only send one message until this user accepts you.")
        if relationship_state == PeerRelationshipState.REQUEST_RECEIVED:
            return MessageSendingPermission(False, "This user is not your contact yet.")
        return MessageSendingPermission(True)

    def get_contact_last_seen_at(self, username: str) -> datetime:
        # TODO: fetch selected contact last-seen datetime from local database OR server [further discussion required]
        return datetime.now()

    def get_contact_chat_items(self, username: str) -> list[StorageRequiredEnvelope | TimestampEnvelope]:
        return self.build_chat_items(self.get_contact_chat_page(username).messages)

    def get_contact_chat_page(
        self,
        username: str,
        *,
        before_timeline_id: int | None = None,
        limit: int | None = None,
    ) -> ChatHistoryPage:
        if not username or username.isspace():
            return ChatHistoryPage(messages=[], has_more=False, next_before_timeline_id=None)

        owner_username = self._logged_in_username.strip()
        normalized_username = username.strip()
        if not owner_username or not normalized_username:
            return ChatHistoryPage(messages=[], has_more=False, next_before_timeline_id=None)
        page_size = limit if limit is not None else Configs.CHAT_PAGE_SIZE

        page: StorageRequiredEnvelopeEntryPage = self._envelope_store.get_chat_page(
            owner_username,
            normalized_username,
            limit=page_size,
            before_timeline_id=before_timeline_id,
        )
        return ChatHistoryPage(
            messages=[entry.envelope for entry in page.entries],
            has_more=page.has_more,
            next_before_timeline_id=page.next_before_timeline_id,
        )

    def build_chat_items(
        self,
        messages: list[StorageRequiredEnvelope],
    ) -> list[BaseEnvelope]:
        return self._build_chat_items_with_timestamps(messages)

    def get_self_destruct_timer_option_for_contact(self, username: str) -> MessageDestructTimerOption:
        if not username:
            return MessageDestructTimerOption.OFF
        return self._envelope_store.get_latest_destruct_timer_option(self._logged_in_username, username)

    # MARK: controller layer command interfaces

    def send_message_to_contact(self, contact_username: str, message_text: str) -> bool:
        """
        Snapshot the contact's current self-destruct timer onto the outgoing message and
        persist it locally only after the message has been submitted to the server.
        """
        if not contact_username or not self.can_send_message(message_text):
            return False
        normalized_username = contact_username.strip()
        if not normalized_username or self._blocking_service.is_blocked(normalized_username):
            return False
        permission = self.get_message_sending_permission(normalized_username)
        if not permission.allowed:
            return False
        sent_at = datetime.now()
        ttl, expire_at = self._build_message_expiration(normalized_username, sent_at)
        message = ChatMessageEnvelope(
            sender=self._logged_in_username,
            receiver=normalized_username,
            msg_id=str(uuid4()),
            sent_at=sent_at,
            message_text=message_text,
            ttl=ttl,
            expire_at=expire_at,
            status=ChatMessageStatus.SENT,
        )
        if normalized_username == self._logged_in_username:
            self._save_local_outgoing_message(normalized_username, message)
            return True
        send_result = self._messaging_protocol.send_message(normalized_username, message)
        if not send_result.submitted:
            return False
        self._mark_outgoing_non_contact_message_sent(normalized_username)
        if send_result.delivered:
            message.status = ChatMessageStatus.DELIVERED
        self._save_local_outgoing_message(normalized_username, message)
        self._notify_message_status_updated(message.msg_id, message.status)
        return True

    def add_temporary_recent_chat(self, username: str) -> None:
        normalized_username = username.strip()
        if not normalized_username or normalized_username in self._recent_contact_usernames:
            return
        self._recent_contact_usernames.add(normalized_username)

    def set_self_destruct_timer_option_for_contact(
        self, contact_username: str, selected_option: MessageDestructTimerOption
    ) -> None:
        if not contact_username:
            return
        normalized_username = contact_username.strip()
        if not normalized_username:
            return

        current_option = self.get_self_destruct_timer_option_for_contact(normalized_username)
        if selected_option == current_option:
            return

        timer_update = DestructTimerUpdateEnvelope(
            sender=self._logged_in_username,
            receiver=normalized_username,
            sent_at=datetime.now(),
            new_timer=selected_option,
        )
        self._envelope_store.save_envelope(self._logged_in_username, timer_update)
        self._recent_contact_store.upsert_recent_contact(self._logged_in_username, normalized_username)
        self._recent_contact_usernames.add(normalized_username)
        self._notify_destruct_timer_updated(normalized_username, selected_option)

        if normalized_username == self._logged_in_username:
            return
        self._messaging_protocol.send_destruct_timer_update(normalized_username, timer_update)

    def start_receiving_from_server(self) -> None:
        self._messaging_protocol.start_receiving_from_server()

    def mark_visible_messages_as_read(self, contact_username: str, visible_message_ids: list[str]) -> list[str]:
        if not contact_username:
            return []
        normalized_username = contact_username.strip()
        if not normalized_username:
            return []

        updated_message_ids = self._envelope_store.mark_incoming_messages_as_read(
            self._logged_in_username,
            normalized_username,
            visible_message_ids,
        )
        if not updated_message_ids:
            return []
        if normalized_username != self._logged_in_username and self._is_contact_or_accepted(normalized_username):
            for message_id in updated_message_ids:
                self._messaging_protocol.send_read_ack(
                    normalized_username,
                    ReadAckEnvelope(msg_id=message_id),
                )
        return updated_message_ids

    def _handle_incoming_message(self, username: str, message: ChatMessageEnvelope) -> None:
        normalized_username = self._normalize_username(username)
        if normalized_username is None:
            return
        if self._blocking_service.is_blocked(normalized_username):
            self._send_message_rejection(normalized_username, message.msg_id)
            return
        if not self._can_accept_incoming_message(normalized_username):
            self._send_message_rejection(normalized_username, message.msg_id)
            return
        self._persist_incoming_envelope(message)
        self._mark_incoming_non_contact_message_received(normalized_username)
        self._refresh_recent_contact(normalized_username)
        self._notify_incoming_message(normalized_username, message)

    def _handle_incoming_destruct_timer_update(
        self,
        username: str,
        timer_update: DestructTimerUpdateEnvelope,
    ) -> None:
        normalized_username = self._normalize_username(username)
        if normalized_username is None:
            return
        self._persist_incoming_envelope(timer_update)
        self._refresh_recent_contact(normalized_username)
        self._notify_destruct_timer_updated(normalized_username, timer_update.new_timer)

    def _handle_incoming_read_ack(self, _username: str, read_ack: ReadAckEnvelope) -> None:
        if self._envelope_store.update_chat_message_status(self._logged_in_username, read_ack.msg_id, ChatMessageStatus.READ):
            self._notify_message_status_updated(read_ack.msg_id, ChatMessageStatus.READ)

    def _handle_incoming_message_rejected(self, username: str, rejection: MessageRejectedEnvelope) -> None:
        normalized_username = self._normalize_username(username)
        if normalized_username is None:
            return
        self._persist_incoming_envelope(rejection)
        self._refresh_recent_contact(normalized_username)
        self._envelope_store.update_chat_message_status(
            self._logged_in_username,
            rejection.rejected_msg_id,
            ChatMessageStatus.REJECTED,
        )
        self._notify_incoming_message_rejection(normalized_username, rejection)

    def _handle_incoming_message_status_update(self, message_id: str, status: ChatMessageStatus) -> None:
        self._notify_message_status_updated(message_id, status)

    def _notify_message_status_updated(self, message_id: str, status: ChatMessageStatus) -> None:
        for callback in list(self._message_status_callbacks):
            callback(message_id, status)

    def _notify_incoming_message(self, username: str, message: ChatMessageEnvelope) -> None:
        for callback in list(self._incoming_message_callbacks):
            callback(username, message)

    def _notify_destruct_timer_updated(self, username: str, option: MessageDestructTimerOption) -> None:
        for callback in list(self._destruct_timer_update_callbacks):
            callback(username, option)

    def _notify_incoming_message_rejection(self, username: str, rejection: MessageRejectedEnvelope) -> None:
        for callback in list(self._incoming_message_rejection_callbacks):
            callback(username, rejection)

    # MARK: controller layer callback registration

    def subscribe_to_incoming_messages(self, callback: Callable[[str, ChatMessageEnvelope], None]) -> None:
        if callback not in self._incoming_message_callbacks:
            self._incoming_message_callbacks.append(callback)

    def subscribe_to_message_destruct_timer_updates(self, callback: Callable[[str, MessageDestructTimerOption], None]) -> None:
        if callback not in self._destruct_timer_update_callbacks:
            self._destruct_timer_update_callbacks.append(callback)

    def subscribe_to_message_status_updates(self, callback: Callable[[str, ChatMessageStatus], None]) -> None:
        if callback not in self._message_status_callbacks:
            self._message_status_callbacks.append(callback)

    def subscribe_to_incoming_message_rejections(self, callback: Callable[[str, MessageRejectedEnvelope], None]) -> None:
        if callback not in self._incoming_message_rejection_callbacks:
            self._incoming_message_rejection_callbacks.append(callback)

    # MARK: helpers

    def _persist_incoming_envelope(self, envelope: StorageRequiredEnvelope) -> None:
        self._envelope_store.save_envelope(self._logged_in_username, envelope)

    def _save_local_outgoing_message(self, contact_username: str, message: ChatMessageEnvelope) -> None:
        self._envelope_store.save_envelope(self._logged_in_username, message)
        self._recent_contact_store.upsert_recent_contact(self._logged_in_username, contact_username)
        self._recent_contact_usernames.add(contact_username)

    def _refresh_recent_contact(self, username: str) -> None:
        self._recent_contact_store.upsert_recent_contact(self._logged_in_username, username)
        self._recent_contact_usernames.add(username)

    def _send_message_rejection(self, username: str, rejected_msg_id: str) -> None:
        if not rejected_msg_id:
            return
        self._messaging_protocol.send_message_rejected(
            username,
            MessageRejectedEnvelope(
                sender=self._logged_in_username,
                receiver=username,
                sent_at=datetime.now(),
                rejected_msg_id=rejected_msg_id,
            ),
        )

    def _normalize_username(self, username: str) -> str | None:
        normalized_username = username.strip()
        return normalized_username or None

    def _is_contact_or_accepted(self, username: str) -> bool:
        return (
            self._contact_store.is_contact(self._logged_in_username, username)
            or self._peer_relationship_store.is_accepted(self._logged_in_username, username)
        )

    def _can_accept_incoming_message(self, username: str) -> bool:
        if username == self._logged_in_username:
            return True
        if self._is_contact_or_accepted(username):
            return True
        relationship_state = self._peer_relationship_store.get_relationship_state(self._logged_in_username, username)
        return relationship_state in {None, PeerRelationshipState.NONE}

    def _mark_outgoing_non_contact_message_sent(self, username: str) -> None:
        if username == self._logged_in_username or self._is_contact_or_accepted(username):
            return
        self._peer_relationship_store.set_relationship_state(
            self._logged_in_username,
            username,
            PeerRelationshipState.REQUEST_SENT,
        )

    def _mark_incoming_non_contact_message_received(self, username: str) -> None:
        if username == self._logged_in_username or self._is_contact_or_accepted(username):
            return
        self._peer_relationship_store.set_relationship_state(
            self._logged_in_username,
            username,
            PeerRelationshipState.REQUEST_RECEIVED,
        )

    def _build_chat_items_with_timestamps(
        self,
        messages: list[StorageRequiredEnvelope],
    ) -> list[StorageRequiredEnvelope | TimestampEnvelope]:
        chat_items: list[StorageRequiredEnvelope | TimestampEnvelope] = []
        previous_sent_at: datetime | None = None

        for message in messages:
            current_sent_at = message.sent_at
            if (previous_sent_at is None) or (current_sent_at - previous_sent_at >= Configs.CHAT_TIMESTAMP_INSERTION_THRESHOLD):
                chat_items.append(TimestampEnvelope(
                    timestamp=current_sent_at,
                ))
            chat_items.append(message)
            previous_sent_at = current_sent_at

        return chat_items

    def _build_message_expiration(self, contact_username: str, sent_at: datetime) -> tuple[int | None, datetime | None]:
        timer_option = self.get_self_destruct_timer_option_for_contact(contact_username)
        ttl_seconds = timer_option.ttl_seconds
        if ttl_seconds is None:
            return None, None
        return ttl_seconds, sent_at + timedelta(seconds=ttl_seconds)
