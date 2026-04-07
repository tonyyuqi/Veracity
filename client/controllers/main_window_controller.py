from controllers.contacts_controller import ContactsController
from controllers.messaging_controller import MessagingController
from gui.main_window import MainWindow
from services.blocking_service import BlockingService
from services.contacts_service import ContactsService


class MainWindowController:
    def __init__(
        self,
        logged_in_username: str = "",
        contacts_controller: ContactsController | None = None,
        messaging_controller: MessagingController | None = None,
    ) -> None:
        self._logged_in_username = logged_in_username
        blocking_service = BlockingService(logged_in_username=logged_in_username)
        contacts_service = ContactsService(logged_in_username=logged_in_username)
        self.contacts_controller = contacts_controller or ContactsController(
            logged_in_username=logged_in_username,
            contacts_service=contacts_service,
            blocking_service=blocking_service,
        )
        self.messaging_controller = messaging_controller or MessagingController(
            logged_in_username=logged_in_username,
            contacts_service=contacts_service,
            blocking_service=blocking_service,
        )
        self.main_window: MainWindow | None = None

    def bind(self, main_window: MainWindow) -> None:
        self.main_window = main_window
        self.main_window.set_logged_in_username(self._logged_in_username)
        self.contacts_controller.set_open_chat_for_contact_handler(self.messaging_controller.open_chat_with_contact)
        self.contacts_controller.bind(main_window)
        self.messaging_controller.bind(main_window)
