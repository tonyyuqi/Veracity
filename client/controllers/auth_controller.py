import logging

from controllers.main_window_controller import MainWindowController
from gui.login_window import LoginWindow
from gui.main_window import MainWindow
from gui.otp_window import OTPWindow
from gui.register_window import RegisterWindow
from services.auth_service import AuthService


logger = logging.getLogger(__name__)


class AuthController:
    def __init__(self, auth_service: AuthService = None) -> None:
        self.auth_service = auth_service or AuthService()
        self.login_window = None
        self.register_window = None
        self.otp_window = None
        self.main_window = None
        self.main_window_controller = None
        self._pending_username = ""
        self._pending_password = ""

    def start(self) -> None:
        if self.login_window is None:
            self.bind(LoginWindow())
        is_restored, restore_message = self.auth_service.restore_session()
        if is_restored:
            logger.info("Startup session restored for user: %s", self.auth_service.logged_in_username)
            is_device_ready, device_message = self.auth_service.ensure_active_device_session()
            logger.info("Startup device session ensure result: ready=%s message=%s", is_device_ready, device_message)
            if is_device_ready:
                self._open_main_window()
                return
            logger.warning("Startup device session ensure failed: %s", device_message)
            if self.login_window is not None:
                self.login_window.display_auth_result(False, device_message)
        else:
            logger.info("Startup session not restored: %s", restore_message)
        self.login_window.show()
        self.login_window.raise_()
        self.login_window.activateWindow()

    def bind(self, login_window) -> None:
        self.login_window = login_window
        self.login_window.login_button.clicked.connect(self.handle_login_window_proceed)
        self.login_window.username_input.returnPressed.connect(self.handle_login_window_proceed)
        self.login_window.password_input.returnPressed.connect(self.handle_login_window_proceed)
        self.login_window.register_button.clicked.connect(self.handle_open_register_window)
    
    def _open_main_window(self) -> None:
        if self.main_window is None:
            self.main_window = MainWindow()
            self.main_window_controller = MainWindowController(logged_in_username=self.auth_service.logged_in_username)
            self.main_window_controller.bind(self.main_window)
            self.main_window.bind_logout_clicked(self.handle_logout_requested)
            self.main_window.open()
        if self.login_window is not None:
            self.login_window.close()

    def handle_login_window_proceed(self) -> None:
        if self.login_window is None:
            return
        username, password = self.login_window.get_credentials()
        username = username.strip()
        if not username or not password:
            self.login_window.display_auth_result(False, "Username and password are required.")
            return
        self._pending_username = username
        self._pending_password = password
        self.handle_open_otp_window()

    def handle_open_otp_window(self) -> None:
        if self.login_window is None:
            return
        if self.otp_window is None:
            self.otp_window = OTPWindow()
            self.otp_window.back_button.clicked.connect(self.handle_back_to_login_window_from_otp_window)
            self.otp_window.continue_button.clicked.connect(self.handle_login_from_otp)
        self.otp_window.clear_otp()
        self.otp_window.show()
        self.otp_window.raise_()
        self.otp_window.activateWindow()
        self.login_window.close()

    def handle_back_to_login_window_from_otp_window(self) -> None:
        if self.login_window is None or self.otp_window is None:
            return
        self._pending_username = ""
        self._pending_password = ""
        self.otp_window.close()
        self.login_window.show()
        self.login_window.raise_()
        self.login_window.activateWindow()

    def handle_login_from_otp(self) -> None:
        if self.otp_window is None:
            return
        otp_code = self.otp_window.get_otp().strip()
        is_success, message = self.auth_service.login(self._pending_username, self._pending_password, otp_code)
        self.otp_window.display_auth_result(is_success, message)
        if not is_success:
            return
        is_device_ready, device_message = self.auth_service.ensure_active_device_session()
        logger.info("Device session ensure result: ready=%s message=%s", is_device_ready, device_message)
        if not is_device_ready:
            self.otp_window.display_auth_result(False, device_message)
            return
        logger.info("Login succeeded for user: %s", self.auth_service.logged_in_username)
        self._pending_username = ""
        self._pending_password = ""
        self._open_main_window()
        self.otp_window.close()

    def handle_logout_requested(self) -> None:
        if self.main_window is None:
            return
        if not self.main_window.confirm_logout():
            return

        if self.main_window_controller is not None:
            self.main_window_controller.shutdown()
        logout_success, logout_message = self.auth_service.logout()
        if not logout_success:
            logger.warning("Server logout failed: %s", logout_message)

        self.main_window.close()
        self.main_window = None
        self.main_window_controller = None
        self._pending_username = ""
        self._pending_password = ""

        if self.login_window is None:
            return
        self.login_window.restore_after_logout()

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
        username, password, confirm_password = self.register_window.get_registration_data()
        is_success, message, otp_uri = self.auth_service.register(username, password, confirm_password)
        if is_success:
            logger.info("Register succeeded for user: %s", username)
        self.register_window.display_register_result(
            is_success,
            message,
            otp_uri,
            otp_verifier=lambda otp_code: self._verify_first_otp_after_register(username, password, otp_code),
        )

    def _verify_first_otp_after_register(self, username: str, password: str, otp_code: str) -> tuple[bool, str]:
        login_result = self.auth_service.auth_api.request_login_from_server(username, password, otp_code)
        if not login_result.is_success:
            return False, login_result.message
        access_token = ""
        if login_result.data:
            access_token = str(login_result.data.get("access_token") or "")
        if access_token:
            self.auth_service.auth_api.request_logout_from_server(access_token)
        return True, "OTP verified."
