from collections.abc import Callable

from gui.main_window import MainWindow
from gui.main_window_components.contact_and_friend_request_list import ContactAndFriendRequestListItemType
from gui.main_window_components.contact_detail import MainWindowContactDetailWidget
from gui.main_window_components.friend_request_detail import MainWindowFriendRequestDetailWidget
from services.contacts_service import ContactsService


class ContactsController:
    def __init__(
        self,
        logged_in_username: str = "",
        contacts_service: ContactsService = None,
        open_chat_for_contact_handler: Callable[[str], None] | None = None,
    ) -> None:
        self.contacts_service = contacts_service or ContactsService(logged_in_username=logged_in_username)
        self.main_window: MainWindow | None = None
        self._open_chat_for_contact_handler = open_chat_for_contact_handler
        self._contact_detail = MainWindowContactDetailWidget()
        self._friend_request_detail = MainWindowFriendRequestDetailWidget()
        self._contact_detail.bind_send_messages_clicked(self._handle_message_clicked)

    def bind(self, main_window: MainWindow) -> None:
        self.main_window = main_window
        self.main_window.bind_contact_or_friend_request_selected(self._handle_item_selected)
        self.main_window.set_contact_and_friend_request_detail_view(self._contact_detail)
        self.main_window.set_contact_and_friend_request_list(
            self.contacts_service.get_friend_requests(),
            self.contacts_service.get_contact_usernames(),
        )

    def set_open_chat_for_contact_handler(self, handler: Callable[[str], None] | None) -> None:
        self._open_chat_for_contact_handler = handler

    def _handle_item_selected(self, item_type: ContactAndFriendRequestListItemType, value: str) -> None:
        if self.main_window is None:
            return
        if item_type == ContactAndFriendRequestListItemType.CONTACT:
            self._contact_detail.set_contact(value)
            self.main_window.set_contact_and_friend_request_detail_view(self._contact_detail)
        elif item_type == ContactAndFriendRequestListItemType.FRIEND_REQUEST:
            self._friend_request_detail.set_friend_request(value)
            self.main_window.set_contact_and_friend_request_detail_view(self._friend_request_detail)

    def _handle_message_clicked(self, username: str) -> None:
        if not username:
            return
        if self._open_chat_for_contact_handler is None:
            return
        self._open_chat_for_contact_handler(username)
