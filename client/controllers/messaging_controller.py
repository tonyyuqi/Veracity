from datetime import datetime

from PySide6.QtCore import QObject, Qt, QTimer, Signal, Slot  # pyright: ignore[reportMissingImports]

from gui.main_window_components.chat_view import MainWindowChatView
from gui.main_window import MainWindow
from gui.main_window_components.recent_contact_list import RecentContactContextMenuAction
from models.chat_message_status import ChatMessageStatus
from models.envelope import (
    ChatMessageEnvelope,
    DestructTimerUpdateEnvelope,
    MessageRejectedEnvelope,
    StorageRequiredEnvelope,
    TimestampEnvelope,
)
from services.blocking_service import BlockingService
from services.contacts_service import ContactsService
from services.message_destruction_service import MessageDestructionService
from services.messaging_service import MessagingService
from models.message_destruct_timer_option import MessageDestructTimerOption
from utils.datetime_utils import DatetimeUtils


class MessagingController(QObject):
    _incoming_message_signal = Signal(str, object)
    _incoming_message_rejected_signal = Signal(str, object)
    _message_status_signal = Signal(str, object)
    _destruct_timer_update_signal = Signal(str, object)

    def __init__(
        self,
        logged_in_username: str = "",
        messaging_service: MessagingService | None = None,
        contacts_service: ContactsService | None = None,
        blocking_service: BlockingService | None = None,
        message_destruction_service: MessageDestructionService | None = None,
    ) -> None:
        super().__init__()
        self._logged_in_username = logged_in_username
        self.contacts_service = contacts_service or ContactsService(logged_in_username=logged_in_username)
        self.blocking_service = blocking_service or BlockingService(logged_in_username=logged_in_username)
        self.messaging_service = messaging_service or MessagingService(
            logged_in_username=logged_in_username,
            blocking_service=self.blocking_service,
        )
        self.message_destruction_service = message_destruction_service or MessageDestructionService(
            logged_in_username=logged_in_username,
        )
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
        self.blocking_service.subscribe_to_blocking_state_updates(self._handle_blocking_state_updated)
        self.contacts_service.subscribe_to_contact_list_updates(self._handle_contact_list_updated)

    def bind(self, main_window) -> None:
        self.main_window = main_window
        self._ensure_message_expiration_timer()
        self.messaging_service.subscribe_to_incoming_messages(self._enqueue_incoming_message_update)
        self.messaging_service.subscribe_to_incoming_message_rejections(self._enqueue_incoming_message_rejected_update)
        self.messaging_service.subscribe_to_message_status_updates(self._enqueue_message_status_update)
        self.messaging_service.subscribe_to_message_destruct_timer_updates(self._enqueue_destruct_timer_update)
        self.messaging_service.retrieve_all_recent_contact_usernames()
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
        self.main_window.set_chat_view(self.chat_view)
        self.main_window.bind_send_message(self.handle_send_message)
        self._delete_expired_messages_and_refresh_ui()
        self._refresh_recent_contact_list()
        self._load_selected_contact_chat()
        self.messaging_service.start_receiving_from_server()

    def _enqueue_incoming_message_update(self, username: str, message: ChatMessageEnvelope) -> None:
        self._incoming_message_signal.emit(username, message)

    def _enqueue_incoming_message_rejected_update(self, username: str, rejection: MessageRejectedEnvelope) -> None:
        self._incoming_message_rejected_signal.emit(username, rejection)

    def _enqueue_message_status_update(self, message_id: str, status: ChatMessageStatus) -> None:
        self._message_status_signal.emit(message_id, status)

    def _enqueue_destruct_timer_update(self, username: str, option: MessageDestructTimerOption) -> None:
        self._destruct_timer_update_signal.emit(username, option)

    @Slot(str, object)
    def _refresh_ui_for_incoming_message(self, _username: str, _message: ChatMessageEnvelope) -> None:
        if self.main_window is None:
            return
        self._refresh_recent_contact_list()
        self._load_selected_contact_chat()

    @Slot(str, object)
    def _handle_message_status_update(self, message_id: str, status: ChatMessageStatus) -> None:
        if self.chat_view is not None:
            self.chat_view.update_message_status(message_id, status)

    @Slot(str, object)
    def _refresh_ui_for_incoming_message_rejected(self, username: str, rejection: MessageRejectedEnvelope) -> None:
        if self.main_window is None:
            return
        self._refresh_recent_contact_list()
        if self.chat_view is None or username != self._selected_contact_username:
            return
        self.chat_view.update_message_status(rejection.rejected_msg_id, ChatMessageStatus.REJECTED)
        self.chat_view.add_message_rejected_mark(rejection)
        QTimer.singleShot(0, self.chat_view.scroll_to_bottom)

    @Slot(str, object)
    def _handle_message_destruct_timer_update(self, username: str, option: MessageDestructTimerOption) -> None:
        if self.chat_view is None:
            return
        self._refresh_recent_contact_list()
        if username != self._selected_contact_username:
            return
        self.chat_view.set_message_destruct_timer_option(option)
        self._load_selected_contact_chat()

    def _load_selected_contact_chat(self) -> None:
        if self.chat_view is None or self.main_window is None:
            return
        selected_username = self._selected_contact_username

        if not selected_username:
            self._loaded_chat_messages = []
            self._loaded_chat_has_more = False
            self._loaded_chat_next_before_timeline_id = None
            self.chat_view.set_header("")
            self.chat_view.set_last_seen_at_label("")
            self.chat_view.set_message_destruct_timer_option(MessageDestructTimerOption.OFF)
            self.chat_view.set_load_older_messages_visible(False)
            self.chat_view.clear_timeline()
            self.main_window.set_message_sending_enabled(False, "Select a contact to send a message.")
            self._schedule_next_message_expiration()
            return

        self.message_destruction_service.delete_expired_messages(contact_username=selected_username)
        last_seen_at = self.messaging_service.get_contact_last_seen_at(selected_username)
        last_seen_text = DatetimeUtils.format_timestamp_text_for_chats(last_seen_at)
        self.chat_view.set_header(selected_username)
        self.chat_view.set_last_seen_at_label(f"Last Seen: {last_seen_text}")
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
        recent_contacts_usernames = self.messaging_service.get_recent_contact_usernames(self._active_search_filter_text)
        self.main_window.set_recent_chat_list_contacts(
            list(recent_contacts_usernames),
            self._selected_contact_username,
            self.messaging_service.get_contacts_unread_counts(list(recent_contacts_usernames)),
            self.blocking_service.all_blocked_usernames(),
        )

    def handle_search_changed(self, filter_text: str) -> None:
        self._refresh_recent_contact_list(filter_text)

    def handle_contact_selected(self, selected_username: str) -> None:
        if not selected_username or not self.messaging_service.has_recent_chat(selected_username):
            return
        self._selected_contact_username = selected_username
        self._load_selected_contact_chat()

    def handle_new_message_clicked(self) -> None:
        if self.main_window is None:
            return
        new_contact_username = self.main_window.prompt_new_message_contact_username()
        if not new_contact_username:
            return
        self.open_chat_with_contact(new_contact_username)

    def open_chat_with_contact(self, username: str) -> None:
        if self.main_window is None or not username:
            return
        normalized_username = username.strip()
        if not normalized_username:
            return
        self.messaging_service.add_temporary_recent_chat(normalized_username)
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
            self.contacts_service.remove_contact(username)
        else:
            self.contacts_service.add_contact(username)
        self._refresh_recent_contact_list()

    def _toggle_block_from_context_menu(self, username: str) -> None:
        if self.blocking_service.is_blocked(username):
            self.blocking_service.unblock_username(username)
            return
        if not self.main_window.confirm_block_contact(username):
            return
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
        if not self.messaging_service.send_message_to_contact(self._selected_contact_username, message_text):
            return
        self.main_window.clear_message_input()
        self._load_selected_contact_chat()

    def handle_self_destruct_timer_changed(self, selected_option: MessageDestructTimerOption) -> None:
        self.messaging_service.set_self_destruct_timer_option_for_contact(
            self._selected_contact_username,
            selected_option,
        )
        self._load_selected_contact_chat()

    def _ensure_message_expiration_timer(self) -> None:
        if self._message_expiration_timer is not None or self.main_window is None:
            return
        self._message_expiration_timer = QTimer(self.main_window)
        self._message_expiration_timer.setSingleShot(True)
        self._message_expiration_timer.timeout.connect(self._handle_message_expiration_timeout)

    def _handle_message_expiration_timeout(self) -> None:
        self._delete_expired_messages_and_refresh_ui()
        self._schedule_next_message_expiration()

    def _delete_expired_messages_and_refresh_ui(self) -> None:
        affected_contacts = self.message_destruction_service.delete_expired_messages(now=datetime.now())
        if not affected_contacts:
            return
        self._refresh_recent_contact_list()
        if self._selected_contact_username in affected_contacts:
            self._load_selected_contact_chat()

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
            return
        permission = self.messaging_service.get_message_sending_permission(selected_username)
        if not permission.allowed:
            self.main_window.set_message_sending_enabled(False, permission.reason)
            return
        self.main_window.set_message_sending_enabled(True)

    def _handle_blocking_state_updated(self, username: str, _is_blocked: bool) -> None:
        self._refresh_recent_contact_list()
        if username == self._selected_contact_username:
            self._update_message_sending_state()

    def _handle_contact_list_updated(self) -> None:
        self._refresh_recent_contact_list()
        if self._selected_contact_username:
            self._update_message_sending_state()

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
        for item in self.messaging_service.build_chat_items(self._loaded_chat_messages):
            if isinstance(item, TimestampEnvelope):
                self.chat_view.add_timestamp(item)
                continue
            if isinstance(item, ChatMessageEnvelope):
                self.chat_view.add_message(item, is_outgoing=item.is_outgoing(self._logged_in_username))
                continue
            if isinstance(item, DestructTimerUpdateEnvelope):
                self.chat_view.add_destruct_timer_update_mark(item)
                continue
            if isinstance(item, MessageRejectedEnvelope):
                self.chat_view.add_message_rejected_mark(item)

        if restore_scroll is not None:
            previous_value, previous_maximum = restore_scroll
            QTimer.singleShot(
                0,
                lambda: self.chat_view.restore_scroll_after_prepend(previous_value, previous_maximum),
            )
        elif scroll_to_bottom:
            QTimer.singleShot(0, self.chat_view.scroll_to_bottom)

        self._sync_visible_messages_as_read()
        self._schedule_next_message_expiration()
