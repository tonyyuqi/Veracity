from network.auth_api import AuthAPI


class AuthService:
    def __init__(self, api_client: AuthAPI = None) -> None:
        self.auth_api = api_client or AuthAPI()
        self._logged_in_username = ""

    @property
    def logged_in_username(self) -> str:
        return self._logged_in_username

    def login(self, username: str, password: str) -> tuple[bool, str]:
        if not username or not password:
            return False, "Username and password are required."

        is_success = self.auth_api.request_login_credential_from_server(username, password)

        if not is_success:
            return False, "Invalid username or password."

        self._logged_in_username = username
        return True, f"Login success. Welcome, {username}."

    def register(self, username: str, email: str, password: str, confirm_password: str) -> tuple[bool, str]:
        normalized_username = username.strip()
        return True, f"Register success. Welcome, {normalized_username or 'user'}."
