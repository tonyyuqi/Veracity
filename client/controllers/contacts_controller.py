from PySide6.QtWidgets import QWidget  # pyright: ignore[reportMissingImports]

from gui.main_window import MainWindow
from services.contacts_service import ContactsService


class ContactsController:
    def __init__(self, logged_in_username: str = "", contacts_service: ContactsService = None) -> None:
        self.contacts_service = contacts_service or ContactsService(logged_in_username=logged_in_username)
        self.main_window: MainWindow | None = None

    def bind(self, main_window: MainWindow) -> None:
        self.main_window = main_window
        self.main_window.set_friend_request_view(QWidget())
        self.main_window.set_friend_request_list(self.contacts_service.get_friend_requests())
