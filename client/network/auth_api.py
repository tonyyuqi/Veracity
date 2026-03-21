import json
from dataclasses import dataclass
from typing import TypedDict
from urllib import error, request

from network.base_api import BaseAPI
from network.helpers.http_error_parser import HttpErrorParser


class RegisterResponseData(TypedDict):
    user_id: str
    otp_uri: str


class LoginResponseData(TypedDict):
    access_token: str
    token_type: str
    expires_at: str
    user_id: str
    username: str


class SessionResponseData(TypedDict):
    user_id: str
    username: str
    session_id: str


@dataclass(frozen=True)
class LoginAPIResult:
    is_success: bool
    message: str
    data: LoginResponseData | None = None


@dataclass(frozen=True)
class RegisterAPIResult:
    is_success: bool
    message: str
    data: RegisterResponseData | None = None


@dataclass(frozen=True)
class LogoutAPIResult:
    is_success: bool
    message: str


@dataclass(frozen=True)
class SessionAPIResult:
    is_success: bool
    message: str
    data: SessionResponseData | None = None
    status_code: int | None = None


class AuthAPI(BaseAPI):
    def __init__(self, base_url: str | None = None, timeout_seconds: float = 8.0) -> None:
        super().__init__(base_url=base_url, timeout_seconds=timeout_seconds)

    def request_login_from_server(self, username: str, password: str, otp_code: str) -> LoginAPIResult:
        payload = json.dumps({
            "username": username,
            "password": password,
            "otp": otp_code,
        }).encode("utf-8")
        login_request = request.Request(
            url=f"{self._base_url}/auth/login",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        try:
            with request.urlopen(login_request, timeout=self._timeout_seconds) as response:
                raw_body = response.read().decode("utf-8")
                data = json.loads(raw_body) if raw_body else {}
                if not isinstance(data, dict):
                    return LoginAPIResult(False, "Unexpected login response.")
                return LoginAPIResult(True, "Login success.", data)
        except error.HTTPError as http_error:
            response_body = http_error.read().decode("utf-8")
            detail = HttpErrorParser.extract_detail(response_body)
            if http_error.code == 400:
                return LoginAPIResult(False, "Bad request.")
            elif http_error.code == 401:
                return LoginAPIResult(False, "Invalid username, password or OTP.")
            elif http_error.code == 422:
                return LoginAPIResult(False, f"Invalid login request with validation errors:\n\n{detail or 'Validation failed.'}")
            elif http_error.code == 429:
                return LoginAPIResult(False, "Too many login attempts. Please try again later.")
            elif http_error.code == 500:
                return LoginAPIResult(False, "Server internal error (500). Please try again later.")
            elif 500 <= http_error.code < 600:
                return LoginAPIResult(False, f"Server error ({http_error.code}). Please try again later.")
            else:
                return LoginAPIResult(False, f"Login failed ({http_error.code}): {detail or 'Request failed with unknown error.'}")
        except (error.URLError, TimeoutError):
            return LoginAPIResult(False, "Cannot connect to server.")
        except json.JSONDecodeError:
            return LoginAPIResult(False, "Server returned malformed response.")

    def request_register_from_server(self, username: str, password: str) -> RegisterAPIResult:
        payload = json.dumps({
            "username": username,
            "password": password,
        }).encode("utf-8")
        register_request = request.Request(
            url=f"{self._base_url}/auth/register",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        try:
            with request.urlopen(register_request, timeout=self._timeout_seconds) as response:
                raw_body = response.read().decode("utf-8")
                data = json.loads(raw_body) if raw_body else {}
                if not isinstance(data, dict):
                    return RegisterAPIResult(False, "Unexpected register response.")
                return RegisterAPIResult(True, "Register success.", data)
        except error.HTTPError as http_error:
            response_body = http_error.read().decode("utf-8")
            detail = HttpErrorParser.extract_detail(response_body)
            if http_error.code == 400:
                return RegisterAPIResult(False, "Bad request.")
            elif http_error.code == 409:
                return RegisterAPIResult(False, "Username already taken.")
            elif http_error.code == 422:
                return RegisterAPIResult(False, f"Invalid registration request with validation errors:\n\n{detail or 'Validation failed.'}")
            elif http_error.code == 429:
                return RegisterAPIResult(False, "Too many registration attempts. Please try again later.")
            elif http_error.code == 500:
                return RegisterAPIResult(False, "Server internal error (500). Please try again later.")
            elif 500 <= http_error.code < 600:
                return RegisterAPIResult(False, f"Server error ({http_error.code}). Please try again later.")
            else:
                return RegisterAPIResult(False, f"Register failed ({http_error.code}): {detail or 'Request failed with unknown error.'}")
        except (error.URLError, TimeoutError):
            return RegisterAPIResult(False, "Cannot connect to server.")
        except json.JSONDecodeError:
            return RegisterAPIResult(False, "Server returned malformed response.")

    def request_logout_from_server(self, access_token: str) -> LogoutAPIResult:
        logout_request = request.Request(
            url=f"{self._base_url}/auth/session",
            headers={"Authorization": f"Bearer {access_token}"},
            method="DELETE",
        )

        try:
            with request.urlopen(logout_request, timeout=self._timeout_seconds):
                return LogoutAPIResult(True, "Logout success.")
        except error.HTTPError as http_error:
            response_body = http_error.read().decode("utf-8")
            detail = HttpErrorParser.extract_detail(response_body)
            if http_error.code == 400:
                return LogoutAPIResult(False, "Bad request.")
            if http_error.code == 401:
                return LogoutAPIResult(False, "Session already expired or invalid.")
            if http_error.code == 500:
                return LogoutAPIResult(False, "Server internal error (500). Please try again later.")
            if 500 <= http_error.code < 600:
                return LogoutAPIResult(False, f"Server error ({http_error.code}). Please try again later.")
            return LogoutAPIResult(False, f"Logout failed ({http_error.code}): {detail or 'Request failed with unknown error.'}")
        except (error.URLError, TimeoutError):
            return LogoutAPIResult(False, "Cannot connect to server.")

    def request_session_from_server(self, access_token: str) -> SessionAPIResult:
        session_request = request.Request(
            url=f"{self._base_url}/auth/session",
            headers={"Authorization": f"Bearer {access_token}"},
            method="GET",
        )

        try:
            with request.urlopen(session_request, timeout=self._timeout_seconds) as response:
                raw_body = response.read().decode("utf-8")
                data = json.loads(raw_body) if raw_body else {}
                if not isinstance(data, dict):
                    return SessionAPIResult(False, "Unexpected session response.")
                return SessionAPIResult(True, "Session is valid.", data, status_code=response.status)
        except error.HTTPError as http_error:
            response_body = http_error.read().decode("utf-8")
            detail = HttpErrorParser.extract_detail(response_body)
            if http_error.code == 400:
                return SessionAPIResult(False, "Bad request.", status_code=http_error.code)
            if http_error.code == 401:
                return SessionAPIResult(False, "Session expired or invalid.", status_code=http_error.code)
            if http_error.code == 500:
                return SessionAPIResult(False, "Server internal error (500). Please try again later.", status_code=http_error.code)
            if 500 <= http_error.code < 600:
                return SessionAPIResult(False, f"Server error ({http_error.code}). Please try again later.", status_code=http_error.code)
            return SessionAPIResult(False, f"Session check failed ({http_error.code}): {detail or 'Request failed with unknown error.'}", status_code=http_error.code)
        except (error.URLError, TimeoutError):
            return SessionAPIResult(False, "Cannot connect to server.")
        except json.JSONDecodeError:
            return SessionAPIResult(False, "Server returned malformed response.")
