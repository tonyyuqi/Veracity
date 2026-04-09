from network.auth_api import AuthAPI
from services.device_session_service import DeviceSessionService
from services.prekey_service import PrekeyService
from storage.access_token_store import AccessTokenStore


class AuthService:
    def __init__(
        self,
        api_client: AuthAPI = None,
        token_store: AccessTokenStore | None = None,
        prekey_service: PrekeyService | None = None,
        device_session_service: DeviceSessionService | None = None,
    ) -> None:
        self.auth_api = api_client or AuthAPI()
        self._token_store = token_store or AccessTokenStore()
        resolved_prekey_service = prekey_service or PrekeyService()
        self._device_session_service = device_session_service or DeviceSessionService(
            auth_api=self.auth_api,
            prekey_service=resolved_prekey_service,
        )
        self._logged_in_username = ""
        self._access_token = ""

    @property
    def logged_in_username(self) -> str:
        return self._logged_in_username

    @property
    def access_token(self) -> str:
        return self._access_token

    def clear_session(self) -> None:
        if self._logged_in_username:
            self._token_store.delete_access_token(self._logged_in_username)
        self._token_store.clear_last_login_username()
        self._access_token = ""
        self._logged_in_username = ""

    def restore_session(self) -> tuple[bool, str]:
        self._access_token = ""
        self._logged_in_username = ""

        last_login_username = self._token_store.get_last_login_username()
        if not last_login_username:
            return False, "No remembered user."

        remembered_access_token = self._token_store.get_access_token(last_login_username)
        if not remembered_access_token:
            self._token_store.clear_last_login_username()
            return False, "Remembered session is missing."

        session_server_validation_result = self.auth_api.request_session_from_server(remembered_access_token)
        if not session_server_validation_result.is_success:
            self._token_store.delete_access_token(last_login_username)
            self._token_store.clear_last_login_username()
            return False, session_server_validation_result.message

        username_from_server = session_server_validation_result.data.get("username")
        if username_from_server != last_login_username:
            self._token_store.delete_access_token(last_login_username)
            self._token_store.clear_last_login_username()
            return False, "Session user mismatch. Please log in again."

        self._logged_in_username = username_from_server
        self._access_token = remembered_access_token
        self._token_store.set_last_login_username(username_from_server)
        return True, f"Session restored. Welcome back, {self._logged_in_username}."

    def logout(self) -> tuple[bool, str]:
        if not self._access_token:
            self.clear_session()
            return True, "No active session."
        api_result = self.auth_api.request_logout_from_server(self._access_token)
        self.clear_session()
        return api_result.is_success, api_result.message

    def login(self, username: str, password: str, otp_code: str) -> tuple[bool, str]:
        self._access_token = ""
        if not username or not password or not otp_code:
            return False, "Username, password and OTP are required."
        if len(otp_code) != 6 or not otp_code.isdigit():
            return False, "OTP must be a 6-digit number."

        api_result = self.auth_api.request_login_from_server(username, password, otp_code)

        if not api_result.is_success:
            return False, api_result.message

        response_data = api_result.data or {}
        access_token = response_data.get("access_token")
        server_username = response_data.get("username")

        if not access_token or not isinstance(access_token, str):
            return False, "Login failed: access token missing in response."

        resolved_username = server_username if isinstance(server_username, str) and server_username else username
        self._access_token = access_token
        self._logged_in_username = resolved_username
        self._token_store.save_access_token(resolved_username, access_token)
        self._token_store.set_last_login_username(resolved_username)
        return True, f"Login success. Welcome, {self._logged_in_username}."

    def ensure_active_device_session(self) -> tuple[bool, str]:
        if not self._logged_in_username or not self._access_token:
            return False, "No active session."
        return self._device_session_service.ensure_active_device_session(
            self._logged_in_username,
            self._access_token,
        )

    def register(self, username: str, password: str, confirm_password: str) -> tuple[bool, str, str | None]:
        normalized_username = username.strip()
        if not normalized_username or not password or not confirm_password:
            return False, "Username, password and confirm password are required.", None
        if password != confirm_password:
            return False, "Password and confirm password do not match.", None

        api_result = self.auth_api.request_register_from_server(normalized_username, password)
        if not api_result.is_success:
            return False, api_result.message, None

        response_data = api_result.data or {}
        otp_uri = response_data.get("otp_uri")
        if isinstance(otp_uri, str) and otp_uri:
            return True, f"Register success for {normalized_username}. Scan the QR code to set up OTP.", otp_uri
        return True, f"Register success. Welcome, {normalized_username}.", None
