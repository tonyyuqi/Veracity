class AuthController:
    def __init__(self, login_window) -> None:
        self.login_window = login_window
        self.login_window.login_button.clicked.connect(self.handle_login)

    def authenticate(self, username: str, password: str) -> tuple[bool, str]:
        username = username.strip()
        if not username or not password:
            return False, "Username and password are required."
        return True, f"Received login for: {username}"

    def handle_login(self) -> None:
        username, password = self.login_window.get_credentials()
        success, message = self.authenticate(username, password)
        if success:
            self.login_window.show_login_success(message)
        else:
            self.login_window.show_login_error(message)
