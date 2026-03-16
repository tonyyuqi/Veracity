from PySide6.QtWidgets import QWidget  # pyright: ignore[reportMissingImports]

from gui.main_window_components.main_window_chat_view import MainWindowChatView
from gui.main_window import MainWindow
from services.messaging_service import MessagingService


class MessagingController:
    def __init__(self, messaging_service: MessagingService = None) -> None:
        self.messaging_service = messaging_service or MessagingService()
        self.main_window: MainWindow = None
        self.chat_view: MainWindowChatView = None

    def bind(self, main_window) -> None:
        self.main_window = main_window
        self.main_window.bind_search_changed(self.handle_search_changed)
        self.main_window.bind_contact_selected(self.handle_contact_selected)
        self.chat_view = MainWindowChatView()
        self.main_window.set_chat_view(self.chat_view)
        self.main_window.bind_send_message(self.handle_send_message)
        self.main_window.set_friend_request_view(QWidget())
        self.main_window.set_recent_contacts(
            self.messaging_service.get_recent_contacts(),
            self.messaging_service.get_selected_contact(),
        )
        self.main_window.set_friend_requests(self.messaging_service.get_friend_requests())
        self._load_active_chat()

    def _load_active_chat(self) -> None:
        if self.chat_view is None:
            return
        title, subtitle = self.messaging_service.get_active_chat_header()
        self.chat_view.set_header(title, subtitle)
        self.chat_view.clear_timeline()

        for item in self.messaging_service.get_active_chat_items():
            item_type = str(item.get("type", ""))
            text = str(item.get("text", ""))
            if item_type == "timestamp":
                self.chat_view.add_timestamp(text)
                continue
            if item_type == "message":
                self.chat_view.add_message(
                    text=text,
                    is_outgoing=bool(item.get("is_outgoing", False)),
                )
        self.chat_view.add_bottom_spacing()
        self.chat_view.scroll_to_bottom()

    def handle_search_changed(self, filter_text: str) -> None:
        if self.main_window is None:
            return
        filtered_contacts = self.messaging_service.get_recent_contacts(filter_text)
        selected_contact = self.messaging_service.get_selected_contact()
        if filtered_contacts and selected_contact not in filtered_contacts:
            self.messaging_service.select_contact(filtered_contacts[0])
            selected_contact = self.messaging_service.get_selected_contact()
        self.main_window.set_recent_contacts(filtered_contacts, selected_contact)
        self._load_active_chat()

    def handle_contact_selected(self, contact_name: str) -> None:
        if not contact_name:
            return
        self.messaging_service.select_contact(contact_name)
        self._load_active_chat()

    def handle_send_message(self) -> None:
        if self.main_window is None:
            return
        message_text = self.main_window.get_message_input_text()
        if not self.messaging_service.can_send_message(message_text):
            return
        self.messaging_service.send_message_to_selected_contact(message_text)
        self.main_window.clear_message_input()
        self._load_active_chat()
