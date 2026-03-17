from PySide6.QtWidgets import QWidget  # pyright: ignore[reportMissingImports]

from gui.main_window_components.chat_view import MainWindowChatView
from gui.main_window import MainWindow
from services.messaging_service import MessagingService
from models.message_destruct_timer_option import MessageDestructTimerOption
from utils.datetime_utils import DatetimeUtils


class MessagingController:
    def __init__(self, messaging_service: MessagingService = None) -> None:
        self.messaging_service = messaging_service or MessagingService()
        self.main_window: MainWindow | None = None
        self.chat_view: MainWindowChatView | None = None
        self._contact_name_to_username: dict[str, str] = {}
        self._username_to_contact_name: dict[str, str] = {}
        self._active_search_filter_text = ""

    def bind(self, main_window) -> None:
        self.main_window = main_window
        self.messaging_service.subscribe_to_incoming_messages(self._refresh_ui_for_incoming_message)
        self.messaging_service.subscribe_to_message_status_updates(self._handle_message_status_update)
        self.messaging_service.subscribe_to_message_destruct_timer_updates(self._handle_message_destruct_timer_update)
        self.main_window.bind_chat_list_search_changed(self.handle_search_changed)
        self.main_window.bind_chat_list_contact_selected(self.handle_contact_selected)
        self.chat_view = MainWindowChatView()
        self.chat_view.bind_self_destruct_timer_changed(self.handle_self_destruct_timer_changed)
        self.main_window.set_chat_view(self.chat_view)
        self.main_window.bind_send_message(self.handle_send_message)
        self.main_window.set_friend_request_view(QWidget())
        self._refresh_contacts_list()
        self.main_window.set_friend_request_list(self.messaging_service.get_friend_requests())
        self._load_selected_contact_chat()
        self.messaging_service.start_receiving_incoming_messages()

    def _refresh_ui_for_incoming_message(self, _username: str, _message: dict[str, object]) -> None:
        if self.main_window is None:
            return
        self._refresh_contacts_list(self._active_search_filter_text)
        self._load_selected_contact_chat()

    def _handle_message_status_update(self, message_id: str, status: str) -> None:
        if self.chat_view is not None:
            self.chat_view.update_message_status(message_id, status)

    def _handle_message_destruct_timer_update(self, username: str, option: MessageDestructTimerOption) -> None:
        if self.chat_view is None:
            return
        if username != self.messaging_service.get_selected_contact_username():
            # Only active-chat UI is updated here; service already handles data updates for all contacts.
            return
        self.chat_view.set_message_destruct_timer_option(option)

    def _load_selected_contact_chat(self) -> None:
        if self.chat_view is None:
            return
        selected_username = self.messaging_service.get_selected_contact_username()

        if selected_username not in self._username_to_contact_name:
            self.chat_view.set_header("")
            self.chat_view.set_last_seen_at_label("")
            self.chat_view.set_message_destruct_timer_option(MessageDestructTimerOption.OFF)
            self.chat_view.clear_timeline()
            return

        title = self.messaging_service.get_selected_contact_name()
        if selected_username and f"@{selected_username}" not in title:
            title = f"{title} (@{selected_username})"
        last_seen_at = self.messaging_service.get_selected_contact_last_seen_at()
        last_seen_text = DatetimeUtils.format_timestamp_text_for_chats(last_seen_at)
        self.chat_view.set_header(title)
        self.chat_view.set_last_seen_at_label(f"Last Seen: {last_seen_text}")
        self.chat_view.set_message_destruct_timer_option(
            self.messaging_service.get_self_destruct_timer_option_for_selected_contact(),
        )
        self.chat_view.clear_timeline()

        for item in self.messaging_service.get_selected_contact_chat_items():
            item_type = str(item.get("type", ""))
            text = str(item.get("text", ""))
            if item_type == "timestamp":
                self.chat_view.add_timestamp(text)
                continue
            if item_type == "message":
                self.chat_view.add_message(
                    message_text=text,
                    is_outgoing=bool(item.get("is_outgoing", False)),
                    message_id=str(item.get("message_id", "")),
                    status=str(item.get("status", "Sent")),
                )
                continue
            if item_type == "system_mark":
                self.chat_view.add_system_mark(text)
        self.chat_view.add_bottom_spacing()
        self.chat_view.scroll_to_bottom()

    def _refresh_contacts_list(self, filter_text: str = "") -> None:
        if self.main_window is None:
            return

        contact_usernames = self.messaging_service.get_recent_contact_usernames(filter_text)
        self._contact_name_to_username.clear()
        self._username_to_contact_name.clear()

        contact_names: list[str] = []
        for username in contact_usernames:
            contact_name = self.messaging_service.get_contact_name_by_username(username)
            if not contact_name or contact_name.isspace():
                contact_name = username
            contact_names.append(contact_name)
            self._contact_name_to_username[contact_name] = username
            self._username_to_contact_name[username] = contact_name

        selected_contact_username = self.messaging_service.get_selected_contact_username()
        selected_contact_contact_name = self._username_to_contact_name.get(selected_contact_username, "")

        self.main_window.set_chat_list_recent_contacts(contact_names, selected_contact_contact_name)

    def handle_search_changed(self, filter_text: str) -> None:
        if self.main_window is None:
            return
        self._active_search_filter_text = filter_text
        self._refresh_contacts_list(filter_text)
        self._load_selected_contact_chat()

    def handle_contact_selected(self, selected_display_name: str) -> None:
        if not selected_display_name:
            return
        selected_username = self._contact_name_to_username.get(selected_display_name, "")
        if not selected_username:
            return
        self.messaging_service.select_contact_by_username(selected_username)
        self._load_selected_contact_chat()

    def handle_send_message(self) -> None:
        if self.main_window is None:
            return
        message_text = self.main_window.get_message_input_text()
        if not self.messaging_service.can_send_message(message_text):
            return
        self.messaging_service.send_message_to_selected_contact(message_text)
        self.main_window.clear_message_input()
        self._load_selected_contact_chat()

    def handle_self_destruct_timer_changed(self, selected_option: MessageDestructTimerOption) -> None:
        self.messaging_service.set_self_destruct_timer_option_for_selected_contact(selected_option)
        self._load_selected_contact_chat()
