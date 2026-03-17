import logging

from controllers.messaging_controller import MessagingController
from gui.main_window import MainWindow
from gui.register_window import RegisterWindow
from services.auth_service import AuthService


logger = logging.getLogger(__name__)


class AuthController:
    def __init__(self, auth_service: AuthService = None) -> None:
        self.auth_service = auth_service or AuthService()
        self.login_window = None
        self.register_window = None
        self.main_window = None
        self.messaging_controller = None

    def bind(self, login_window) -> None:
        self.login_window = login_window
        self.login_window.login_button.clicked.connect(self.handle_login)
        self.login_window.username_input.returnPressed.connect(self.handle_login)
        self.login_window.password_input.returnPressed.connect(self.handle_login)
        self.login_window.register_button.clicked.connect(self.handle_open_register_window)

    def handle_login(self) -> None:
        if self.login_window is None:
            return
        username, password = self.login_window.get_credentials()
        is_success, message = self.auth_service.login(username, password)
        if is_success:
            logger.info("Login succeeded for user: %s", username)
        self.login_window.display_auth_result(is_success, message)
        if is_success:
            if self.main_window is None:
                self.main_window = MainWindow()
                self.messaging_controller = MessagingController(logged_in_username=self.auth_service.logged_in_username)
                self.messaging_controller.bind(self.main_window)
            self.main_window.open()
            self.login_window.close()

    def handle_open_register_window(self) -> None:
        if self.login_window is None:
            return
        if self.register_window is None:
            self.register_window = RegisterWindow()
            self.register_window.register_button.clicked.connect(self.handle_register)
        self.register_window.show()
        self.register_window.raise_()
        self.register_window.activateWindow()

    def handle_register(self) -> None:
        if self.register_window is None:
            return
        username, email, password, confirm_password = self.register_window.get_registration_data()
        is_success, message = self.auth_service.register(username, email, password, confirm_password)
        if is_success:
            logger.info("Register succeeded for user: %s", username.strip())
        self.register_window.display_register_result(is_success, message)
