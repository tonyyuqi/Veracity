from datetime import datetime

from PySide6.QtCore import QObject, Qt, QTimer, Signal, Slot  # pyright: ignore[reportMissingImports]
from PySide6.QtWidgets import QMessageBox  # pyright: ignore[reportMissingImports]

from gui.fingerprint_dialog import FingerprintDialog
from gui.main_window_components.chat_view import MainWindowChatView
from gui.main_window import MainWindow
from gui.peer_new_fingerprint_confirmation_dialog import PeerNewFingerprintConfirmationDialog
from gui.main_window_components.recent_contact_list import RecentContactContextMenuAction
from models.chat_message_status import ChatMessageStatus
from models.pending_peer_relationship_state import PendingPeerRelationshipState
from models.envelope import (
    AcceptFriendRequestEnvelope,
    BaseEnvelope,
    CancelFriendRequestEnvelope,
    ChatMessageEnvelope,
    DeclineFriendRequestEnvelope,
    DestructTimerUpdateEnvelope,
    FriendRequestEnvelope,
    MessageRejectedEnvelope,
    StorageRequiredEnvelope,
    TimestampEnvelope,
    TrustPeerIdentityEnvelope,
)
from services.blocking_service import BlockingService
from services.contacts_service import ContactsService
from services.friend_request_service import FriendRequestService, PendingPeerRelationshipStateUpdate
from services.message_destruction_service import MessageDestructionService
from services.messaging_service import MessagingService
from services.recent_contact_service import RecentContactService
from services.user_lookup_service import UserLookupService
from models.message_destruct_timer_option import MessageDestructTimerOption


class MessagingController(QObject):
    _incoming_message_signal = Signal(str, object)
    _incoming_friend_request_signal = Signal(str, object)
    _incoming_accept_friend_request_signal = Signal(str, object)
    _incoming_decline_friend_request_signal = Signal(str, object)
    _incoming_cancel_friend_request_signal = Signal(str, object)
    _incoming_message_rejected_signal = Signal(str, object)
    _message_status_signal = Signal(str, object)
    _destruct_timer_update_signal = Signal(str, object)
    _pending_peer_relationship_state_signal = Signal(object)
    _peer_identity_state_signal = Signal(str)

    def __init__(
        self,
        logged_in_username: str = "",
        messaging_service: MessagingService | None = None,
        friend_request_service: FriendRequestService | None = None,
        recent_contact_service: RecentContactService | None = None,
        contacts_service: ContactsService | None = None,
        blocking_service: BlockingService | None = None,
        message_destruction_service: MessageDestructionService | None = None,
        user_lookup_service: UserLookupService | None = None,
    ) -> None:
        super().__init__()
        self._logged_in_username = logged_in_username
        self.blocking_service = blocking_service or BlockingService(logged_in_username=logged_in_username)
        recent_contact_service = recent_contact_service or RecentContactService(logged_in_username=logged_in_username)
        self.contacts_service = contacts_service or ContactsService(logged_in_username=logged_in_username)
        self.messaging_service = messaging_service or MessagingService(
            logged_in_username=logged_in_username,
            blocking_service=self.blocking_service,
            contacts_service=self.contacts_service,
            recent_contact_service=recent_contact_service,
        )
        self.friend_request_service = friend_request_service or FriendRequestService(
            logged_in_username=logged_in_username,
            blocking_service=self.blocking_service,
            recent_contact_service=recent_contact_service,
        )
        self.recent_contact_service = recent_contact_service
        self.message_destruction_service = message_destruction_service or MessageDestructionService(
            logged_in_username=logged_in_username,
        )
        self.user_lookup_service = user_lookup_service or UserLookupService(logged_in_username=logged_in_username)
        self.main_window: MainWindow | None = None
        self.chat_view: MainWindowChatView | None = None
        self._selected_contact_username = ""
        self._active_search_filter_text = ""
        self._loaded_chat_messages: list[StorageRequiredEnvelope] = []
        self._loaded_chat_has_more = False
        self._loaded_chat_next_before_timeline_id: int | None = None
        self._message_expiration_timer: QTimer | None = None
        self._incoming_message_signal.connect(
            self._refresh_ui_for_incoming_message,
            Qt.ConnectionType.QueuedConnection,
        )
        self._incoming_friend_request_signal.connect(
            self._refresh_ui_for_incoming_friend_request,
            Qt.ConnectionType.QueuedConnection,
        )
        self._incoming_accept_friend_request_signal.connect(
            self._refresh_ui_for_incoming_accept_friend_request,
            Qt.ConnectionType.QueuedConnection,
        )
        self._incoming_decline_friend_request_signal.connect(
            self._refresh_ui_for_incoming_decline_friend_request,
            Qt.ConnectionType.QueuedConnection,
        )
        self._incoming_cancel_friend_request_signal.connect(
            self._refresh_ui_for_incoming_cancel_friend_request,
            Qt.ConnectionType.QueuedConnection,
        )
        self._incoming_message_rejected_signal.connect(
            self._refresh_ui_for_incoming_message_rejected,
            Qt.ConnectionType.QueuedConnection,
        )
        self._message_status_signal.connect(
            self._handle_message_status_update,
            Qt.ConnectionType.QueuedConnection,
        )
        self._destruct_timer_update_signal.connect(
            self._handle_message_destruct_timer_update,
            Qt.ConnectionType.QueuedConnection,
        )
        self._pending_peer_relationship_state_signal.connect(
            self._handle_pending_peer_relationship_state_update_queued,
            Qt.ConnectionType.QueuedConnection,
        )
        self._peer_identity_state_signal.connect(
            self._handle_peer_identity_state_update,
            Qt.ConnectionType.QueuedConnection,
        )
        self.blocking_service.subscribe_to_blocking_state_updates(self._handle_blocking_state_updated)
        self.contacts_service.subscribe_to_contact_list_updates(self._handle_contact_list_updated)

    def bind(self, main_window) -> None:
        self.main_window = main_window
        self._ensure_message_expiration_timer()
        self.messaging_service.subscribe_to_incoming_messages(self._enqueue_incoming_message_update)
        self.friend_request_service.subscribe_to_incoming_friend_requests(self._enqueue_incoming_friend_request_update)
        self.friend_request_service.subscribe_to_incoming_accept_friend_requests(
            self._enqueue_incoming_accept_friend_request_update,
        )
        self.friend_request_service.subscribe_to_incoming_decline_friend_requests(
            self._enqueue_incoming_decline_friend_request_update,
        )
        self.friend_request_service.subscribe_to_incoming_cancel_friend_requests(
            self._enqueue_incoming_cancel_friend_request_update,
        )
        self.messaging_service.subscribe_to_incoming_message_rejections(self._enqueue_incoming_message_rejected_update)
        self.messaging_service.subscribe_to_message_status_updates(self._enqueue_message_status_update)
        self.messaging_service.subscribe_to_message_destruct_timer_updates(self._enqueue_destruct_timer_update)
        self.messaging_service.subscribe_to_peer_identity_state_updates(self._enqueue_peer_identity_state_update)
        self.friend_request_service.subscribe_to_pending_peer_relationship_state_updates(
            self._enqueue_pending_peer_relationship_state_update,
        )
        self.recent_contact_service.load_recent_contact_usernames()
        self.main_window.bind_recent_contact_list_search_changed(self.handle_search_changed)
        self.main_window.bind_recent_contact_list_contact_selected(self.handle_contact_selected)
        self.main_window.bind_recent_contact_list_new_message_clicked(self.handle_new_message_clicked)
        self.main_window.bind_recent_contact_list_context_menu_action(self.handle_contact_context_menu_action)
        self.main_window.bind_recent_contact_list_is_contact(self.contacts_service.is_contact)
        self.main_window.bind_window_activation_changed(self._sync_visible_messages_as_read)
        self.chat_view = MainWindowChatView()
        self.chat_view.bind_self_destruct_timer_changed(self.handle_self_destruct_timer_changed)
        self.chat_view.bind_timeline_scrolled(self._sync_visible_messages_as_read)
        self.chat_view.bind_load_older_messages_clicked(self.handle_load_older_messages)
        self.chat_view.bind_message_request_accept_clicked(self._handle_message_request_accept_clicked)
        self.chat_view.bind_message_request_cancel_clicked(self._handle_message_request_cancel_clicked)
        self.chat_view.bind_message_request_decline_clicked(self._handle_message_request_decline_clicked)
        self.chat_view.bind_message_request_block_clicked(self._handle_message_request_block_clicked)
        self.chat_view.bind_try_send_friend_request_clicked(self._handle_try_send_friend_request_clicked)
        self.chat_view.bind_view_peer_fingerprint_clicked(self._handle_view_peer_fingerprint_requested)
        self.chat_view.bind_view_selected_peer_fingerprint_clicked(self._handle_view_selected_peer_fingerprint_requested)
        self.main_window.set_chat_view(self.chat_view)
        self.main_window.bind_send_message(self.handle_send_message)
        self.main_window.bind_self_fingerprint_clicked(self._handle_view_own_fingerprint_requested)
        self._delete_expired_messages_and_update_ui()
        self._refresh_recent_contact_list()
        self._load_selected_contact_chat()
        self.messaging_service.start_receiving_from_server()

    def shutdown(self) -> None:
        self.messaging_service.stop_receiving_from_server()
        if self._message_expiration_timer is not None:
            self._message_expiration_timer.stop()

    def _enqueue_incoming_message_update(self, username: str, message: ChatMessageEnvelope) -> None:
        self._incoming_message_signal.emit(username, message)

    def _enqueue_incoming_friend_request_update(self, username: str, request: FriendRequestEnvelope) -> None:
        self._incoming_friend_request_signal.emit(username, request)

    def _enqueue_incoming_accept_friend_request_update(
        self,
        username: str,
        acceptance: AcceptFriendRequestEnvelope,
    ) -> None:
        self._incoming_accept_friend_request_signal.emit(username, acceptance)

    def _enqueue_incoming_decline_friend_request_update(
        self,
        username: str,
        decline: DeclineFriendRequestEnvelope,
    ) -> None:
        self._incoming_decline_friend_request_signal.emit(username, decline)

    def _enqueue_incoming_cancel_friend_request_update(
        self,
        username: str,
        cancel: CancelFriendRequestEnvelope,
    ) -> None:
        self._incoming_cancel_friend_request_signal.emit(username, cancel)

    def _enqueue_incoming_message_rejected_update(self, username: str, rejection: MessageRejectedEnvelope) -> None:
        self._incoming_message_rejected_signal.emit(username, rejection)

    def _enqueue_message_status_update(self, message_id: str, status: ChatMessageStatus) -> None:
        self._message_status_signal.emit(message_id, status)

    def _enqueue_destruct_timer_update(self, username: str, timer_update: DestructTimerUpdateEnvelope) -> None:
        self._destruct_timer_update_signal.emit(username, timer_update)

    def _enqueue_pending_peer_relationship_state_update(self, update: PendingPeerRelationshipStateUpdate) -> None:
        self._pending_peer_relationship_state_signal.emit(update)

    def _enqueue_peer_identity_state_update(self, username: str) -> None:
        self._peer_identity_state_signal.emit(username)

    @Slot(str, object)
    def _refresh_ui_for_incoming_message(self, username: str, message: ChatMessageEnvelope) -> None:
        if self.main_window is None:
            return
        self._refresh_recent_contact_list()
        if self.chat_view is None or username != self._selected_contact_username:
            return
        self._append_chat_envelope(message)
        self._schedule_scroll_to_bottom_and_sync_visible_reads()

    @Slot(str, object)
    def _refresh_ui_for_incoming_friend_request(self, username: str, request: FriendRequestEnvelope) -> None:
        if self.main_window is None:
            return
        self._refresh_recent_contact_list()
        if self.chat_view is None or username != self._selected_contact_username:
            return
        self._append_chat_envelope(request)
        self._sync_message_request_prompt_for_selected_chat()
        self._update_message_sending_state()
        QTimer.singleShot(0, self.chat_view.scroll_to_bottom)

    @Slot(str, object)
    def _refresh_ui_for_incoming_accept_friend_request(
        self,
        username: str,
        acceptance: AcceptFriendRequestEnvelope,
    ) -> None:
        if self.chat_view is None or username != self._selected_contact_username:
            return
        self.chat_view.remove_message_request_prompt()
        self._append_chat_envelope(acceptance)
        self._update_message_sending_state()
        QTimer.singleShot(0, self.chat_view.scroll_to_bottom)

    @Slot(str, object)
    def _refresh_ui_for_incoming_decline_friend_request(
        self,
        username: str,
        decline: DeclineFriendRequestEnvelope,
    ) -> None:
        if self.chat_view is None or username != self._selected_contact_username:
            return
        self.chat_view.remove_message_request_prompt()
        self._append_chat_envelope(decline)
        self._update_message_sending_state()
        QTimer.singleShot(0, self.chat_view.scroll_to_bottom)

    @Slot(str, object)
    def _refresh_ui_for_incoming_cancel_friend_request(
        self,
        username: str,
        cancel: CancelFriendRequestEnvelope,
    ) -> None:
        if self.chat_view is None or username != self._selected_contact_username:
            return
        self.chat_view.remove_message_request_prompt()
        self._append_chat_envelope(cancel)
        self._update_message_sending_state()
        QTimer.singleShot(0, self.chat_view.scroll_to_bottom)

    @Slot(str, object)
    def _handle_message_status_update(self, message_id: str, status: ChatMessageStatus) -> None:
        if self.chat_view is not None:
            self.chat_view.update_message_status(message_id, status)
        self._update_message_sending_state()

    @Slot(str, object)
    def _refresh_ui_for_incoming_message_rejected(self, username: str, rejection: MessageRejectedEnvelope) -> None:
        if self.main_window is None:
            return
        if self.chat_view is None or username != self._selected_contact_username:
            return
        self.chat_view.update_message_status(rejection.rejected_msg_id, ChatMessageStatus.REJECTED)
        self._append_chat_envelope(rejection)
        QTimer.singleShot(0, self.chat_view.scroll_to_bottom)

    @Slot(str, object)
    def _handle_message_destruct_timer_update(self, username: str, timer_update: DestructTimerUpdateEnvelope) -> None:
        if self.chat_view is None:
            return
        if username != self._selected_contact_username:
            return
        self.chat_view.set_message_destruct_timer_option(timer_update.new_timer)
        self._append_chat_envelope(timer_update)
        QTimer.singleShot(0, self.chat_view.scroll_to_bottom)

    @Slot(object)
    def _handle_pending_peer_relationship_state_update_queued(self, update: PendingPeerRelationshipStateUpdate) -> None:
        self._handle_pending_peer_relationship_state_updated(update)

    @Slot(str)
    def _handle_peer_identity_state_update(self, username: str) -> None:
        if username == self._selected_contact_username:
            self._update_message_sending_state()

    def _load_selected_contact_chat(self) -> None:
        if self.chat_view is None or self.main_window is None:
            return
        selected_username = self._selected_contact_username

        if not selected_username:
            self._loaded_chat_messages = []
            self._loaded_chat_has_more = False
            self._loaded_chat_next_before_timeline_id = None
            self.chat_view.set_header("")
            self.chat_view.set_peer_fingerprint_button_enabled(False)
            self.chat_view.set_message_destruct_timer_option(MessageDestructTimerOption.OFF)
            self.chat_view.set_load_older_messages_visible(False)
            self.chat_view.clear_timeline()
            self._update_message_sending_state()
            self._schedule_next_message_expiration()
            return

        self.message_destruction_service.delete_expired_messages(contact_username=selected_username)
        self.chat_view.set_header(selected_username)
        self.chat_view.set_peer_fingerprint_button_enabled(selected_username != self._logged_in_username)
        self.chat_view.set_message_destruct_timer_option(
            self.messaging_service.get_self_destruct_timer_option_for_contact(selected_username)
        )
        chat_page = self.messaging_service.get_contact_chat_page(selected_username)
        self._loaded_chat_messages = list(chat_page.messages)
        self._loaded_chat_has_more = chat_page.has_more
        self._loaded_chat_next_before_timeline_id = chat_page.next_before_timeline_id
        self._render_loaded_chat(scroll_to_bottom=True)
        self._update_message_sending_state()

    def handle_load_older_messages(self) -> None:
        if (
            self.chat_view is None
            or not self._selected_contact_username
            or not self._loaded_chat_has_more
            or self._loaded_chat_next_before_timeline_id is None
        ):
            return

        previous_scroll_value = self.chat_view.timeline_scrollbar_value()
        previous_scroll_maximum = self.chat_view.timeline_scrollbar_maximum()
        older_page = self.messaging_service.get_contact_chat_page(
            self._selected_contact_username,
            before_timeline_id=self._loaded_chat_next_before_timeline_id,
        )
        if not older_page.messages:
            self._loaded_chat_has_more = False
            self._loaded_chat_next_before_timeline_id = None
            self.chat_view.set_load_older_messages_visible(False)
            return

        self._loaded_chat_messages = list(older_page.messages) + self._loaded_chat_messages
        self._loaded_chat_has_more = older_page.has_more
        self._loaded_chat_next_before_timeline_id = older_page.next_before_timeline_id
        self._render_loaded_chat(
            scroll_to_bottom=False,
            restore_scroll=(previous_scroll_value, previous_scroll_maximum),
        )

    def _refresh_recent_contact_list(self, filter_text: str | None = None) -> None:
        if self.main_window is None:
            return
        if filter_text is not None:
            self._active_search_filter_text = filter_text
        recent_contacts_usernames = self.recent_contact_service.get_recent_contact_usernames(self._active_search_filter_text)
        if self._selected_contact_username:
            recent_contacts_usernames.add(self._selected_contact_username)
        unread_counts = self.messaging_service.get_contacts_unread_counts(list(recent_contacts_usernames))
        pending_request_unread_counts = self.friend_request_service.get_pending_request_unread_counts(
            list(recent_contacts_usernames),
        )
        for username, count in pending_request_unread_counts.items():
            unread_counts[username] = unread_counts.get(username, 0) + count
        self.main_window.set_recent_chat_list_contacts(
            list(recent_contacts_usernames),
            self._selected_contact_username,
            unread_counts,
            self.blocking_service.all_blocked_usernames(),
        )

    def handle_search_changed(self, filter_text: str) -> None:
        self._refresh_recent_contact_list(filter_text)

    def handle_contact_selected(self, selected_username: str) -> None:
        if not selected_username or not self.recent_contact_service.has_recent_chat(selected_username):
            return
        self._selected_contact_username = selected_username
        self._load_selected_contact_chat()

    def handle_new_message_clicked(self) -> None:
        if self.main_window is None:
            return
        new_contact_username = self.main_window.prompt_new_message_contact_username()
        if not new_contact_username:
            return
        lookup_result = self.user_lookup_service.lookup_existing_user(new_contact_username)
        resolved_username = lookup_result.username or new_contact_username.strip().lower()
        if not lookup_result.is_success:
            self.main_window.inform_user_lookup_failed(lookup_result.message)
            return
        if not lookup_result.exists:
            self.main_window.inform_user_not_found(resolved_username)
            return
        self.open_chat_with_contact(resolved_username)

    def open_chat_with_contact(self, username: str) -> None:
        if self.main_window is None or not username:
            return
        normalized_username = username.strip()
        if not normalized_username:
            return
        self.recent_contact_service.add_recent_contact_if_missing(normalized_username)
        self._selected_contact_username = normalized_username
        self._refresh_recent_contact_list()
        self.main_window.show_messages_section()
        self._load_selected_contact_chat()

    def handle_contact_context_menu_action(self, action: RecentContactContextMenuAction, username: str) -> None:
        normalized_username = username.strip()
        if not normalized_username or self.main_window is None:
            return

        if action == RecentContactContextMenuAction.TOGGLE_CONTACT:
            self._toggle_contact_from_context_menu(normalized_username)
            return
        if action == RecentContactContextMenuAction.TOGGLE_BLOCK:
            self._toggle_block_from_context_menu(normalized_username)
            return

    def _toggle_contact_from_context_menu(self, username: str) -> None:
        if self.contacts_service.is_contact(username):
            if self.main_window is not None and not self.main_window.confirm_remove_contact(username):
                return
            self.contacts_service.remove_contact(username)
        else:
            self._prompt_and_send_friend_request(username)
            return
        if username == self._selected_contact_username:
            self._update_message_sending_state()
            self._sync_message_request_prompt_for_selected_chat()

    def _toggle_block_from_context_menu(self, username: str) -> None:
        if self.blocking_service.is_blocked(username):
            self.blocking_service.unblock_username(username)
            return
        if not self.main_window.confirm_block_contact(username):
            return
        self.friend_request_service.cancel_message_request(username)
        self.blocking_service.block_username(username)

    def handle_send_message(self) -> None:
        if self.main_window is None:
            return
        if self._selected_contact_username and self.blocking_service.is_blocked(self._selected_contact_username):
            self._update_message_sending_state()
            return
        message_text = self.main_window.get_message_input_text()
        if not self.messaging_service.can_send_message(message_text):
            return
        if self._selected_contact_username == self._logged_in_username or self.contacts_service.is_contact(
            self._selected_contact_username,
        ):
            outgoing_envelope = self.messaging_service.send_message_to_contact(
                self._selected_contact_username,
                message_text,
            )
        else:
            outgoing_envelope = self.friend_request_service.send_friend_request(
                self._selected_contact_username,
                message_text,
            )
        if outgoing_envelope is None:
            return
        self.main_window.clear_message_input()
        self._append_chat_envelope(outgoing_envelope)
        self._update_message_sending_state()
        self._sync_message_request_prompt_for_selected_chat()
        if self.chat_view is not None:
            QTimer.singleShot(0, self.chat_view.scroll_to_bottom)

    def handle_self_destruct_timer_changed(self, selected_option: MessageDestructTimerOption) -> None:
        self.messaging_service.set_self_destruct_timer_option_for_contact(
            self._selected_contact_username,
            selected_option,
        )

    def _ensure_message_expiration_timer(self) -> None:
        if self._message_expiration_timer is not None or self.main_window is None:
            return
        self._message_expiration_timer = QTimer(self.main_window)
        self._message_expiration_timer.setSingleShot(True)
        self._message_expiration_timer.timeout.connect(self._handle_message_expiration_timeout)

    def _handle_message_expiration_timeout(self) -> None:
        self._delete_expired_messages_and_update_ui()
        self._schedule_next_message_expiration()

    def _delete_expired_messages_and_update_ui(self) -> None:
        expired_entries = self.message_destruction_service.delete_expired_messages(now=datetime.now())
        if not expired_entries:
            return
        affected_contacts = {entry.peer_username for entry in expired_entries}
        self._refresh_recent_contact_list()
        if self._selected_contact_username in affected_contacts:
            selected_username = self._selected_contact_username
            expired_message_ids = {
                entry.msg_id
                for entry in expired_entries
                if entry.peer_username == selected_username and entry.msg_id
            }
            if expired_message_ids:
                self._loaded_chat_messages = [
                    envelope
                    for envelope in self._loaded_chat_messages
                    if not (
                        isinstance(envelope, ChatMessageEnvelope)
                        and envelope.msg_id in expired_message_ids
                    )
                ]
                if self.chat_view is not None:
                    for message_id in expired_message_ids:
                        self.chat_view.remove_message(message_id)

    def _schedule_next_message_expiration(self) -> None:
        if self._message_expiration_timer is None:
            return
        next_expire_at = self.message_destruction_service.get_next_message_expire_at()
        if next_expire_at is None:
            self._message_expiration_timer.stop()
            return
        delay_ms = max(0, int((next_expire_at - datetime.now()).total_seconds() * 1000))
        self._message_expiration_timer.start(delay_ms)

    def _sync_visible_messages_as_read(self) -> None:
        if not self._should_sync_visible_messages_as_read():
            return
        visible_message_ids = self.chat_view.visible_incoming_message_ids()
        if not visible_message_ids:
            return
        updated_message_ids = self.messaging_service.mark_visible_messages_as_read(
            self._selected_contact_username,
            visible_message_ids,
        )
        if updated_message_ids:
            self._refresh_recent_contact_list()

    def _should_sync_visible_messages_as_read(self) -> bool:
        return bool(
            self.main_window is not None
            and self.chat_view is not None
            and self._selected_contact_username
            and self.main_window.isActiveWindow()
            and self.chat_view.isVisible()
        )

    def _update_message_sending_state(self) -> None:
        if self.main_window is None:
            return
        selected_username = self._selected_contact_username.strip()
        if not selected_username:
            self.main_window.set_message_sending_enabled(False, "Select a chat to send a message.")
            self._set_self_destruct_timer_enabled(False, "Select a chat to change the self-destruct timer.")
            return

        direct_message_permission = self.messaging_service.get_direct_message_permission(selected_username)
        if direct_message_permission.allowed:
            self.main_window.set_message_sending_enabled(True, "Send a message.")
            self._set_self_destruct_timer_enabled(True)
            return

        self._set_self_destruct_timer_enabled(
            False,
            direct_message_permission.reason or "Self-destruct timer is unavailable.",
        )
        if not direct_message_permission.requires_contact:
            self.main_window.set_message_sending_enabled(
                False,
                direct_message_permission.reason or "Message sending is unavailable.",
            )
            return

        permission = self.friend_request_service.get_friend_request_initiation_permission(selected_username)
        if not permission.allowed:
            self.main_window.set_message_sending_enabled(False, permission.reason)
            return
        self.main_window.set_message_sending_enabled(
            True,
            "You have not added this user as a friend. This message will be a friend request.",
        )

    def _set_self_destruct_timer_enabled(self, enabled: bool, reason: str | None = None) -> None:
        if self.chat_view is not None:
            self.chat_view.set_self_destruct_timer_enabled(enabled, reason)

    def _handle_message_request_accept_clicked(self, username: str) -> None:
        normalized_username = username.strip()
        if not normalized_username:
            return
        if not self.friend_request_service.accept_message_request(normalized_username):
            return
        if normalized_username == self._selected_contact_username:
            if self.chat_view is not None:
                self.chat_view.remove_message_request_prompt()
                self.chat_view.add_friend_request_accepted_mark()
                QTimer.singleShot(0, self.chat_view.scroll_to_bottom)
            self._update_message_sending_state()

    def _handle_message_request_decline_clicked(self, username: str) -> None:
        normalized_username = username.strip()
        if not normalized_username:
            return
        if not self.friend_request_service.decline_message_request(normalized_username):
            return
        if normalized_username == self._selected_contact_username:
            if self.chat_view is not None:
                self.chat_view.remove_message_request_prompt()
                self.chat_view.add_friend_request_declined_mark()
                QTimer.singleShot(0, self.chat_view.scroll_to_bottom)
            self._update_message_sending_state()

    def _handle_message_request_cancel_clicked(self, username: str) -> None:
        normalized_username = username.strip()
        if not normalized_username:
            return
        if not self.friend_request_service.cancel_message_request(normalized_username):
            return
        if normalized_username == self._selected_contact_username:
            if self.chat_view is not None:
                self.chat_view.remove_message_request_prompt()
                self.chat_view.add_friend_request_cancelled_mark()
                QTimer.singleShot(0, self.chat_view.scroll_to_bottom)
            self._update_message_sending_state()

    def _handle_message_request_block_clicked(self, username: str) -> None:
        normalized_username = username.strip()
        if not normalized_username or self.main_window is None:
            return
        if not self.main_window.confirm_block_contact(normalized_username):
            return
        self.friend_request_service.cancel_message_request(normalized_username)
        self.blocking_service.block_username(normalized_username)
        self._refresh_recent_contact_list()
        if normalized_username == self._selected_contact_username:
            self._sync_message_request_prompt_for_selected_chat()
            self._update_message_sending_state()

    def _handle_try_send_friend_request_clicked(self) -> None:
        if not self._selected_contact_username:
            return
        self._prompt_and_send_friend_request(self._selected_contact_username)

    def _handle_blocking_state_updated(self, username: str, _is_blocked: bool) -> None:
        self._refresh_recent_contact_list()
        if username == self._selected_contact_username:
            self._sync_message_request_prompt_for_selected_chat()
            self._update_message_sending_state()

    def _handle_contact_list_updated(self) -> None:
        if self._selected_contact_username:
            self._update_message_sending_state()
            self._sync_message_request_prompt_for_selected_chat()

    def _handle_pending_peer_relationship_state_updated(self, update: PendingPeerRelationshipStateUpdate) -> None:
        if update.new_state == PendingPeerRelationshipState.RECEIVED or update.new_state is None:
            self._refresh_recent_contact_list()
        if update.username == self._selected_contact_username:
            self._update_message_sending_state()
            self._sync_message_request_prompt_for_selected_chat()

    def _sync_message_request_prompt_for_selected_chat(self) -> None:
        if self.chat_view is None or not self._selected_contact_username:
            return
        selected_username = self._selected_contact_username
        pending_state = self.friend_request_service.get_pending_message_request_state(selected_username)
        if pending_state == PendingPeerRelationshipState.RECEIVED:
            self.chat_view.add_message_request_receiver_side_prompt(
                selected_username,
                decline_removes_contact=self.contacts_service.is_contact(selected_username),
            )
        elif pending_state == PendingPeerRelationshipState.SENT:
            self.chat_view.add_message_request_sender_side_prompt(selected_username)
        else:
            self.chat_view.remove_message_request_prompt()

    def _render_loaded_chat(
        self,
        *,
        scroll_to_bottom: bool,
        restore_scroll: tuple[int, int] | None = None,
    ) -> None:
        if self.chat_view is None:
            return

        self.chat_view.set_load_older_messages_visible(self._loaded_chat_has_more)
        self.chat_view.clear_timeline()
        for item in self.messaging_service.build_chat_items_with_timestamps(self._loaded_chat_messages):
            self._render_chat_item(item)

        self._sync_message_request_prompt_for_selected_chat()

        if restore_scroll is not None:
            previous_value, previous_maximum = restore_scroll
            QTimer.singleShot(
                0,
                lambda: self.chat_view.restore_scroll_after_prepend(previous_value, previous_maximum),
            )
        elif scroll_to_bottom:
            self._schedule_scroll_to_bottom_and_sync_visible_reads()

        self._sync_visible_messages_as_read()
        self._schedule_next_message_expiration()

    def _schedule_scroll_to_bottom_and_sync_visible_reads(self) -> None:
        if self.chat_view is None:
            return
        QTimer.singleShot(0, self._scroll_to_bottom_and_sync_visible_reads)

    def _scroll_to_bottom_and_sync_visible_reads(self) -> None:
        if self.chat_view is None:
            return
        self.chat_view.scroll_to_bottom()
        self._sync_visible_messages_as_read()

    def _append_chat_envelope(self, envelope: StorageRequiredEnvelope) -> None:
        if self.chat_view is None:
            return

        previous_last_message = self._loaded_chat_messages[-1] if self._loaded_chat_messages else None
        self._loaded_chat_messages.append(envelope)
        appended_items = self.messaging_service.build_chat_items_with_timestamps(
            [previous_last_message, envelope] if previous_last_message is not None else [envelope]
        )
        if previous_last_message is not None:
            appended_items = appended_items[2:]

        for item in appended_items:
            self._render_chat_item(item)

        self._schedule_next_message_expiration()

    def _render_chat_item(self, item: BaseEnvelope) -> None:
        if self.chat_view is None:
            return

        renderers = {
            TimestampEnvelope: lambda value: self.chat_view.add_timestamp(value),
            ChatMessageEnvelope: lambda value: self.chat_view.add_message(
                value,
                is_outgoing=value.is_outgoing(self._logged_in_username),
            ),
            FriendRequestEnvelope: lambda value: self.chat_view.add_friend_request(
                value,
                is_outgoing=value.sender == self._logged_in_username,
            ),
            AcceptFriendRequestEnvelope: lambda _value: self.chat_view.add_friend_request_accepted_mark(),
            DeclineFriendRequestEnvelope: lambda _value: self.chat_view.add_friend_request_declined_mark(),
            CancelFriendRequestEnvelope: lambda _value: self.chat_view.add_friend_request_cancelled_mark(),
            DestructTimerUpdateEnvelope: lambda value: self.chat_view.add_destruct_timer_update_mark(value),
            MessageRejectedEnvelope: lambda value: self.chat_view.add_message_rejected_mark(value),
            TrustPeerIdentityEnvelope: lambda _value: self.chat_view.add_trust_peer_identity_mark(),
        }
        renderer = renderers.get(type(item))
        if renderer is not None:
            renderer(item)

    def _prompt_and_send_friend_request(self, username: str) -> bool:
        if self.main_window is None:
            return False
        normalized_username = username.strip()
        if not normalized_username:
            return False
        permission = self.friend_request_service.get_friend_request_initiation_permission(normalized_username)
        if not permission.allowed:
            self.main_window.inform_pending_friend_request(permission.reason)
            return False
        request_message = self.main_window.prompt_friend_request_message(normalized_username)
        if request_message is None:
            return False
        outgoing_envelope = self.friend_request_service.send_friend_request(normalized_username, request_message)
        if outgoing_envelope is None:
            return False

        if normalized_username == self._selected_contact_username and self.chat_view is not None:
            self._append_chat_envelope(outgoing_envelope)
            self._update_message_sending_state()
            self._sync_message_request_prompt_for_selected_chat()
            QTimer.singleShot(0, self.chat_view.scroll_to_bottom)
            return True

        self.open_chat_with_contact(normalized_username)
        return True

    def _handle_view_peer_fingerprint_requested(self, username: str) -> None:
        if self.main_window is None:
            return
        normalized_username = username.strip()
        if not normalized_username:
            return

        identity_view = self.messaging_service.get_latest_contact_identity_fingerprint_view(normalized_username)
        if identity_view is None:
            QMessageBox.warning(
                self.main_window,
                "Fingerprint unavailable",
                "The latest peer fingerprint is not available yet. "
                "Please send a message first to check if the peer fingerprint has changed.",
            )
            return

        dialog = PeerNewFingerprintConfirmationDialog(normalized_username, identity_view.fingerprint, self.main_window)
        dialog.exec()
        if dialog.decision() != PeerNewFingerprintConfirmationDialog.TRUST_DECISION:
            self._update_message_sending_state()
            return

        is_success, message, trust_envelope = self.messaging_service.trust_contact_identity(normalized_username)
        if not is_success:
            QMessageBox.warning(self.main_window, "Trust failed", message)
        elif trust_envelope is not None and normalized_username == self._selected_contact_username and self.chat_view is not None:
            self._append_chat_envelope(trust_envelope)
            self._schedule_scroll_to_bottom_and_sync_visible_reads()
        self._update_message_sending_state()

    def _handle_view_selected_peer_fingerprint_requested(self) -> None:
        if self.main_window is None:
            return
        normalized_username = self._selected_contact_username.strip()
        if not normalized_username or normalized_username == self._logged_in_username:
            return
        identity_view = self.messaging_service.get_contact_identity_fingerprint_view(normalized_username)
        if identity_view is None:
            QMessageBox.warning(
                self.main_window,
                "Fingerprint unavailable",
                "The latest peer fingerprint is not available yet. "
                "Please send a message first to check if the peer fingerprint has changed.",
            )
            return
        dialog = FingerprintDialog.for_peer_identity(
            identity_view.username,
            identity_view.fingerprint,
            peer_device_id=identity_view.device_id,
            parent=self.main_window,
        )
        dialog.exec()

    def _handle_view_own_fingerprint_requested(self) -> None:
        if self.main_window is None:
            return
        identity_view = self.messaging_service.get_own_identity_fingerprint_view()
        if identity_view is None:
            QMessageBox.warning(
                self.main_window,
                "Fingerprint unavailable",
                "Your local identity fingerprint is not available yet.",
            )
            return
        dialog = FingerprintDialog.for_own_identity(
            identity_view.username,
            identity_view.device_id,
            identity_view.fingerprint,
            parent=self.main_window,
        )
        dialog.exec()
