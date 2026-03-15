from network.auth_api import AuthAPI


class AuthService:
    def __init__(self, api_client: AuthAPI = None) -> None:
        self.auth_api = api_client or AuthAPI()

    def login(self, username: str, password: str) -> tuple[bool, str]:
        normalized_username = username.strip()
        normalized_password = password.strip()

        if not normalized_username or not normalized_password:
            return False, "Username and password are required."

        is_success = self.auth_api.request_login_credential_from_server(
            normalized_username,
            normalized_password,
        )

        if not is_success:
            return False, "Invalid username or password."

        return True, f"Login success. Welcome, {normalized_username}."

    def register(self, username: str, email: str, password: str, confirm_password: str) -> tuple[bool, str]:
        normalized_username = username.strip()
        return True, f"Register success. Welcome, {normalized_username or 'user'}."
