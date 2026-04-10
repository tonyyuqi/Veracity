"""
Outbound (many-to-one: four trigger sites converge into one encrypted pipe)
---------------------------------------------------------------------------

  MessagingService                     MessagingProtocol        SecureMessagingProtocol
  ─────────────────                    ─────────────────        ──────────────────────
  send_message_to_contact ─→ ChatMsg ─┐
  set_self_destruct_timer ─→ Timer   ─┤  _send_base_envelope   send_envelope
  mark_visible_as_read    ─→ ReadAck ─┤  ──────────────────→   ─────────────→  encrypt
  _send_delivery_ack      ─→ Ack     ─┤                                        + send
  _send_message_rejection ─→ Reject  ─┘

  All five envelope types serialize to JSON, encrypt uniformly, and leave
  over a single network call.  SecureMessagingProtocol never inspects the
  envelope contents — it is opaque bytes in, opaque bytes out.

Inbound (one-to-many: one decrypted stream fans out by envelope type)
----------------------------------------------------------------------

  Network → SecureMessagingProtocol → MessagingProtocol → MessagingService
            decrypt + deserialize     isinstance dispatch  _handle_incoming_*
                                        │
                              ┌─────────┼──────────────┬──────────┬──────────────┐
                              ▼         ▼              ▼          ▼              ▼
                          ChatMsg  DeliveryAck      ReadAck     Timer         Reject
"""
from datetime import datetime, timedelta
from dataclasses import dataclass
from typing import Callable
from uuid import uuid4

from configs import Configs
from crypto.fingerprint import compute_peer_fingerprint
from models.chat_message_status import ChatMessageStatus
from models.envelope import (
    BaseEnvelope,
    ChatMessageEnvelope,
    DeliveryAckEnvelope,
    DestructTimerUpdateEnvelope,
    MessageRejectedEnvelope,
    ReadAckEnvelope,
    StorageRequiredEnvelope,
    TimestampEnvelope,
    TrustPeerIdentityEnvelope,
)
from models.message_destruct_timer_option import MessageDestructTimerOption
from protocol.messaging_protocol import MessagingProtocol
from services.blocking_service import BlockingService
from services.contacts_service import ContactsService
from services.envelope_service import EnvelopeService, StorageRequiredEnvelopeEntryPage
from services.peer_identity_service import PeerIdentityService
from services.recent_contact_service import RecentContactService
from network.messaging_api import PeerIdentitySnapshot, SendPacketResult, ServerRefusedAck
from storage.identity_key_store import IdentityKeyStore


@dataclass(frozen=True, slots=True)
class ChatHistoryPage:
    messages: list[StorageRequiredEnvelope]
    has_more: bool
    next_before_timeline_id: int | None


@dataclass(frozen=True, slots=True)
class OwnIdentityFingerprintView:
    username: str
    device_id: str
    fingerprint: str


@dataclass(frozen=True, slots=True)
class ContactIdentityFingerprintView:
    username: str
    device_id: str
    fingerprint: str


@dataclass(frozen=True, slots=True)
class DirectMessagePermission:
    allowed: bool
    reason: str | None = None
    requires_contact: bool = False


class MessagingService:
    def __init__(
        self,
        logged_in_username: str = "",
        messaging_protocol: MessagingProtocol | None = None,
        blocking_service: BlockingService | None = None,
        contacts_service: ContactsService | None = None,
        envelope_service: EnvelopeService | None = None,
        recent_contact_service: RecentContactService | None = None,
        peer_identity_service: PeerIdentityService | None = None,
        identity_key_store: IdentityKeyStore | None = None,
    ) -> None:
        self._logged_in_username = logged_in_username
        self._messaging_protocol = messaging_protocol or MessagingProtocol(logged_in_username)
        self._blocking_service = blocking_service or BlockingService(logged_in_username=logged_in_username)
        self._envelope_service = envelope_service or EnvelopeService()
        self._contacts_service = contacts_service or ContactsService(
            logged_in_username=logged_in_username,
            protocol=self._messaging_protocol,
        )
        self._recent_contact_service = recent_contact_service or RecentContactService(logged_in_username=logged_in_username)
        self._peer_identity_service = peer_identity_service or PeerIdentityService(logged_in_username=logged_in_username)
        self._identity_key_store = identity_key_store or IdentityKeyStore()
        self._incoming_message_callbacks: list[Callable[[str, ChatMessageEnvelope], None]] = []
        self._incoming_message_rejection_callbacks: list[Callable[[str, MessageRejectedEnvelope], None]] = []
        self._message_status_callbacks: list[Callable[[str, ChatMessageStatus], None]] = []
        self._destruct_timer_update_callbacks: list[Callable[[str, DestructTimerUpdateEnvelope], None]] = []
        self._peer_identity_state_callbacks: list[Callable[[str], None]] = []
        self._messaging_protocol.subscribe_to_incoming_messages(self._handle_incoming_message)
        self._messaging_protocol.subscribe_to_incoming_delivery_acks(self._handle_incoming_delivery_ack)
        self._messaging_protocol.subscribe_to_incoming_destruct_timer_updates(self._handle_incoming_destruct_timer_update)
        self._messaging_protocol.subscribe_to_incoming_read_acks(self._handle_incoming_read_ack)
        self._messaging_protocol.subscribe_to_incoming_message_rejections(self._handle_incoming_message_rejected)

    # MARK: controller layer query interfaces

    def get_contacts_unread_counts(self, contact_usernames: list[str]) -> dict[str, int]:
        if not contact_usernames:
            return {}
        return self._envelope_service.get_contacts_unread_counts(self._logged_in_username, contact_usernames)

    def can_send_message(self, message_text: str) -> bool:
        return bool(message_text) and not message_text.isspace()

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

        page: StorageRequiredEnvelopeEntryPage = self._envelope_service.get_chat_page(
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

    def get_self_destruct_timer_option_for_contact(self, username: str) -> MessageDestructTimerOption:
        if not username:
            return MessageDestructTimerOption.OFF
        return self._envelope_service.get_latest_destruct_timer_option(self._logged_in_username, username)

    def is_contact_identity_trusted(self, username: str) -> bool:
        normalized_username = username.strip()
        if not normalized_username:
            return True
        return self._peer_identity_service.is_latest_peer_trusted(normalized_username)

    def get_contact_identity_fingerprint_view(self, username: str) -> ContactIdentityFingerprintView | None:
        normalized_username = username.strip()
        if not normalized_username:
            return None
        peer_identity = self._peer_identity_service.last_trusted_peer_identity(normalized_username)
        if peer_identity is None:
            return None
        return ContactIdentityFingerprintView(
            username=peer_identity.peer_username,
            device_id=peer_identity.peer_device_id,
            fingerprint=peer_identity.fingerprint,
        )

    def get_latest_contact_identity_fingerprint_view(self, username: str) -> ContactIdentityFingerprintView | None:
        normalized_username = username.strip()
        if not normalized_username:
            return None
        peer_identity = self._peer_identity_service.latest_peer_identity(normalized_username)
        if peer_identity is None:
            return None
        return ContactIdentityFingerprintView(
            username=peer_identity.peer_username,
            device_id=peer_identity.peer_device_id,
            fingerprint=peer_identity.fingerprint,
        )

    def get_own_identity_fingerprint_view(self) -> OwnIdentityFingerprintView | None:
        if not self._logged_in_username:
            return None
        identity = self._identity_key_store.get(self._logged_in_username)
        if identity is None:
            return None
        return OwnIdentityFingerprintView(
            username=self._logged_in_username,
            device_id=identity.device_id,
            fingerprint=compute_peer_fingerprint(
                identity.device_id,
                identity.signing_pub,
                identity.dh_pub,
            ),
        )

    def get_direct_message_permission(self, username: str) -> DirectMessagePermission:
        normalized_username = username.strip()
        if not normalized_username:
            return DirectMessagePermission(False)
        if self._blocking_service.is_blocked(normalized_username):
            return DirectMessagePermission(
                False,
                "You cannot send messages to blocked contacts.",
            )
        if not self.is_contact_identity_trusted(normalized_username):
            return DirectMessagePermission(
                False,
                "Peer identity changed. Review the new fingerprint before sending more messages.",
            )
        if normalized_username != self._logged_in_username and not self._is_contact(normalized_username):
            return DirectMessagePermission(
                False,
                "Add this user as a friend before using direct messaging features.",
                requires_contact=True,
            )
        return DirectMessagePermission(True)

    def trust_contact_identity(self, username: str) -> tuple[bool, str, TrustPeerIdentityEnvelope | None]:
        normalized_username = username.strip()
        if not normalized_username:
            return False, "Peer username is required.", None

        peer_identity = self._peer_identity_service.latest_peer_identity(normalized_username)
        if peer_identity is None:
            return False, "No peer identity is available to trust.", None
        trusted_device_id = peer_identity.peer_device_id

        trust_result = self._messaging_protocol.trust_recipient_device(
            normalized_username,
            trusted_device_id,
        )
        if not trust_result.is_success:
            return False, trust_result.message, None

        if not self._messaging_protocol.rebuild_session(normalized_username):
            return False, "The new peer identity was accepted, but session rebuild failed.", None
        refreshed_identity = self._peer_identity_service.latest_peer_identity(normalized_username)
        if refreshed_identity is None or refreshed_identity.peer_device_id != trusted_device_id:
            return False, "Peer identity changed again while rebuilding the session. Review the latest fingerprint and try again.", None
        if not self._peer_identity_service.trust_peer_identity(normalized_username, trusted_device_id):
            return False, "The new peer identity was accepted, but local trust update failed.", None
        trust_envelope = TrustPeerIdentityEnvelope(
            sender=self._logged_in_username,
            receiver=normalized_username,
            sent_at=datetime.now(),
        )
        self._envelope_service.save_envelope(self._logged_in_username, trust_envelope)
        self._notify_peer_identity_state_changed(normalized_username)
        return True, "Trusted the new peer identity and rebuilt the session.", trust_envelope

    # MARK: controller layer command interfaces

    def send_message_to_contact(self, contact_username: str, message_text: str) -> ChatMessageEnvelope | None:
        """
        Snapshot the contact's current self-destruct timer onto the outgoing message,
        persist it locally, then reconcile its status with the server response.
        """
        if not contact_username or not self.can_send_message(message_text):
            return None
        normalized_username = contact_username.strip()
        if not normalized_username:
            return None
        if not self.get_direct_message_permission(normalized_username).allowed:
            return None

        message = self._build_outgoing_chat_message(normalized_username, message_text)
        self._save_local_outgoing_message(normalized_username, message)

        if normalized_username == self._logged_in_username:
            return message

        send_result = self._messaging_protocol.send_message(normalized_username, message)
        return self._resolve_outgoing_send_result(normalized_username, message, send_result)

    def set_self_destruct_timer_option_for_contact(
        self, contact_username: str, selected_option: MessageDestructTimerOption
    ) -> DestructTimerUpdateEnvelope | None:
        if not contact_username:
            return None
        normalized_username = contact_username.strip()
        if not normalized_username:
            return None
        if not self.get_direct_message_permission(normalized_username).allowed:
            return None

        current_option = self.get_self_destruct_timer_option_for_contact(normalized_username)
        if selected_option == current_option:
            return None

        timer_update = DestructTimerUpdateEnvelope(
            sender=self._logged_in_username,
            receiver=normalized_username,
            sent_at=datetime.now(),
            new_timer=selected_option,
        )
        self._envelope_service.save_envelope(self._logged_in_username, timer_update)
        self._notify_destruct_timer_updated(normalized_username, timer_update)

        if normalized_username == self._logged_in_username:
            return timer_update
        self._messaging_protocol.send_destruct_timer_update(normalized_username, timer_update)
        return timer_update

    def start_receiving_from_server(self) -> None:
        self._messaging_protocol.start_receiving_from_server()

    def stop_receiving_from_server(self) -> None:
        self._messaging_protocol.stop_receiving_from_server()

    def mark_visible_messages_as_read(self, contact_username: str, visible_message_ids: list[str]) -> list[str]:
        if not contact_username:
            return []
        normalized_username = contact_username.strip()
        if not normalized_username:
            return []

        updated_message_ids = self._envelope_service.mark_incoming_messages_as_read(
            self._logged_in_username,
            normalized_username,
            visible_message_ids,
        )
        if not updated_message_ids:
            return []
        if normalized_username != self._logged_in_username and self._is_contact(normalized_username):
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
        self._add_recent_contact_if_missing(normalized_username)
        self._send_delivery_ack(normalized_username, message.msg_id)
        self._notify_incoming_message(normalized_username, message)

    def _handle_incoming_delivery_ack(self, _username: str, delivery_ack: DeliveryAckEnvelope) -> None:
        if self._update_local_message_status(delivery_ack.msg_id, ChatMessageStatus.DELIVERED):
            self._notify_message_status_updated(delivery_ack.msg_id, ChatMessageStatus.DELIVERED)

    def _build_outgoing_chat_message(self, username: str, message_text: str) -> ChatMessageEnvelope:
        sent_at = datetime.now()
        ttl, expire_at = self._build_message_expiration(username, sent_at)
        return ChatMessageEnvelope(
            sender=self._logged_in_username,
            receiver=username,
            msg_id=str(uuid4()),
            sent_at=sent_at,
            message_text=message_text,
            ttl=ttl,
            expire_at=expire_at,
            status=ChatMessageStatus.SENT,
        )

    def _resolve_outgoing_send_result(
        self,
        username: str,
        message: ChatMessageEnvelope,
        send_result: SendPacketResult,
    ) -> ChatMessageEnvelope:
        if send_result.submitted:
            return message
        if send_result.server_refused_ack and self._handle_server_refused_ack(
            username,
            message,
            send_result.server_refused_ack,
        ):
            return message
        self._update_local_message_status(message.msg_id, ChatMessageStatus.SEND_FAILED)
        message.status = ChatMessageStatus.SEND_FAILED
        self._notify_message_status_updated(message.msg_id, ChatMessageStatus.SEND_FAILED)
        return message

    def _handle_server_refused_ack(
        self,
        username: str,
        message: ChatMessageEnvelope,
        server_refused_ack: ServerRefusedAck,
    ) -> bool:
        self._record_new_peer_identity(
            username,
            server_refused_ack.peer_identity,
            trust_if_first_seen=False,
        )
        self._update_local_message_status(message.msg_id, ChatMessageStatus.SERVER_REFUSED)
        message.status = ChatMessageStatus.SERVER_REFUSED
        self._notify_message_status_updated(message.msg_id, ChatMessageStatus.SERVER_REFUSED)
        self._notify_peer_identity_state_changed(username)
        return True

    def _handle_incoming_destruct_timer_update(
        self,
        username: str,
        timer_update: DestructTimerUpdateEnvelope,
    ) -> None:
        normalized_username = self._normalize_username(username)
        if normalized_username is None:
            return
        if not self.get_direct_message_permission(normalized_username).allowed:
            return
        self._persist_incoming_envelope(timer_update)
        self._notify_destruct_timer_updated(normalized_username, timer_update)

    def _handle_incoming_read_ack(self, _username: str, read_ack: ReadAckEnvelope) -> None:
        if self._update_local_message_status(read_ack.msg_id, ChatMessageStatus.READ):
            self._notify_message_status_updated(read_ack.msg_id, ChatMessageStatus.READ)

    def _handle_incoming_message_rejected(self, username: str, rejection: MessageRejectedEnvelope) -> None:
        normalized_username = self._normalize_username(username)
        if normalized_username is None:
            return
        self._persist_incoming_envelope(rejection)
        self._update_local_message_status(rejection.rejected_msg_id, ChatMessageStatus.REJECTED)
        self._notify_incoming_message_rejection(normalized_username, rejection)

    def _notify_message_status_updated(self, message_id: str, status: ChatMessageStatus) -> None:
        for callback in list(self._message_status_callbacks):
            callback(message_id, status)

    def _notify_incoming_message(self, username: str, message: ChatMessageEnvelope) -> None:
        for callback in list(self._incoming_message_callbacks):
            callback(username, message)

    def _notify_destruct_timer_updated(self, username: str, timer_update: DestructTimerUpdateEnvelope) -> None:
        for callback in list(self._destruct_timer_update_callbacks):
            callback(username, timer_update)

    def _notify_incoming_message_rejection(self, username: str, rejection: MessageRejectedEnvelope) -> None:
        for callback in list(self._incoming_message_rejection_callbacks):
            callback(username, rejection)

    def _notify_peer_identity_state_changed(self, username: str) -> None:
        for callback in list(self._peer_identity_state_callbacks):
            callback(username)

    # MARK: controller layer callback registration

    def subscribe_to_incoming_messages(self, callback: Callable[[str, ChatMessageEnvelope], None]) -> None:
        if callback not in self._incoming_message_callbacks:
            self._incoming_message_callbacks.append(callback)

    def subscribe_to_message_destruct_timer_updates(self, callback: Callable[[str, DestructTimerUpdateEnvelope], None]) -> None:
        if callback not in self._destruct_timer_update_callbacks:
            self._destruct_timer_update_callbacks.append(callback)

    def subscribe_to_message_status_updates(self, callback: Callable[[str, ChatMessageStatus], None]) -> None:
        if callback not in self._message_status_callbacks:
            self._message_status_callbacks.append(callback)

    def subscribe_to_incoming_message_rejections(self, callback: Callable[[str, MessageRejectedEnvelope], None]) -> None:
        if callback not in self._incoming_message_rejection_callbacks:
            self._incoming_message_rejection_callbacks.append(callback)

    def subscribe_to_peer_identity_state_updates(self, callback: Callable[[str], None]) -> None:
        if callback not in self._peer_identity_state_callbacks:
            self._peer_identity_state_callbacks.append(callback)

    # MARK: helpers

    def _persist_incoming_envelope(self, envelope: StorageRequiredEnvelope) -> None:
        self._envelope_service.save_envelope(self._logged_in_username, envelope)

    def _save_local_outgoing_message(self, contact_username: str, message: ChatMessageEnvelope) -> None:
        self._envelope_service.save_envelope(self._logged_in_username, message)

    def _add_recent_contact_if_missing(self, username: str) -> None:
        self._recent_contact_service.add_recent_contact_if_missing(username)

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

    def _send_delivery_ack(self, username: str, msg_id: str) -> None:
        if not msg_id or username == self._logged_in_username:
            return
        self._messaging_protocol.send_delivery_ack(
            username,
            DeliveryAckEnvelope(msg_id=msg_id),
        )

    def _update_local_message_status(self, msg_id: str, status: ChatMessageStatus) -> bool:
        if not msg_id:
            return False
        return self._envelope_service.update_chat_message_status(
            self._logged_in_username,
            msg_id,
            status,
        )

    def _record_new_peer_identity(
        self,
        username: str,
        peer_identity: PeerIdentitySnapshot | None,
        *,
        trust_if_first_seen: bool = True,
    ) -> None:
        if peer_identity is None:
            return
        self._peer_identity_service.record_new_peer_identity(
            username,
            peer_identity.peer_device_id,
            peer_identity.identity_signing_key,
            peer_identity.identity_dh_key,
            trust_if_first_seen=trust_if_first_seen,
        )

    def _normalize_username(self, username: str) -> str | None:
        normalized_username = username.strip()
        return normalized_username or None

    def _is_contact(self, username: str) -> bool:
        return self._contacts_service.is_contact(username)

    def _can_accept_incoming_message(self, username: str) -> bool:
        if username == self._logged_in_username:
            return True
        return self._is_contact(username)

    def build_chat_items_with_timestamps(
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
