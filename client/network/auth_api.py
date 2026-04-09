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
    session_id: str
    device_id: str | None


class SessionResponseData(TypedDict):
    user_id: str
    username: str
    session_id: str
    device_id: str | None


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
            match http_error.code:
                case 400:
                    return LoginAPIResult(False, "Bad request.")
                case 401:
                    return LoginAPIResult(False, "Invalid username, password or OTP.")
                case 422:
                    return LoginAPIResult(
                        False,
                        f"Invalid login request with validation errors:\n\n{detail or 'Validation failed.'}",
                    )
                case 429:
                    return LoginAPIResult(False, "Too many login attempts. Please try again later.")
                case 500:
                    return LoginAPIResult(False, "Server internal error (500). Please try again later.")
                case code if 500 <= code < 600:
                    return LoginAPIResult(False, f"Server error ({code}). Please try again later.")
                case code:
                    return LoginAPIResult(
                        False,
                        f"Login failed ({code}): {detail or 'Request failed with unknown error.'}",
                    )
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
            match http_error.code:
                case 400:
                    return RegisterAPIResult(False, "Bad request.")
                case 409:
                    return RegisterAPIResult(False, "Username already taken.")
                case 422:
                    return RegisterAPIResult(
                        False,
                        f"Invalid registration request with validation errors:\n\n{detail or 'Validation failed.'}",
                    )
                case 429:
                    return RegisterAPIResult(False, "Too many registration attempts. Please try again later.")
                case 500:
                    return RegisterAPIResult(False, "Server internal error (500). Please try again later.")
                case code if 500 <= code < 600:
                    return RegisterAPIResult(False, f"Server error ({code}). Please try again later.")
                case code:
                    return RegisterAPIResult(
                        False,
                        f"Register failed ({code}): {detail or 'Request failed with unknown error.'}",
                    )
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
            match http_error.code:
                case 400:
                    return LogoutAPIResult(False, "Bad request.")
                case 401:
                    return LogoutAPIResult(False, "Session already expired or invalid.")
                case 500:
                    return LogoutAPIResult(False, "Server internal error (500). Please try again later.")
                case code if 500 <= code < 600:
                    return LogoutAPIResult(False, f"Server error ({code}). Please try again later.")
                case code:
                    return LogoutAPIResult(
                        False,
                        f"Logout failed ({code}): {detail or 'Request failed with unknown error.'}",
                    )
        except (error.URLError, TimeoutError):
            return LogoutAPIResult(False, "Cannot connect to server.")

    def request_session_from_server(self, access_token: str) -> SessionAPIResult:
        session_request = self._authorized_request(
            path="/auth/session",
            access_token=access_token,
            method="GET",
        )
        return self._execute_session_request(
            session_request,
            success_message="Session is valid.",
            unexpected_message="Unexpected session response.",
            bad_request_message="Bad request.",
            unauthorized_message="Session expired or invalid.",
            server_error_prefix="Session check failed",
        )

    def request_bind_session_device(
        self,
        access_token: str,
        device_id: str,
        bind_signature: str,
    ) -> SessionAPIResult:
        payload = json.dumps({
            "device_id": device_id,
            "bind_signature": bind_signature,
        }).encode("utf-8")
        session_request = request.Request(
            url=f"{self._base_url}/auth/session/device",
            data=payload,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {access_token}",
            },
            method="PUT",
        )
        return self._execute_session_request(
            session_request,
            success_message="Device session restored.",
            unexpected_message="Unexpected device-bind response.",
            bad_request_message="Bad request.",
            unauthorized_message="Session expired or invalid.",
            server_error_prefix="Device bind failed",
        )

    def _authorized_request(self, path: str, access_token: str, method: str) -> request.Request:
        return request.Request(
            url=f"{self._base_url}{path}",
            headers={"Authorization": f"Bearer {access_token}"},
            method=method,
        )

    def _execute_session_request(
        self,
        session_request: request.Request,
        *,
        success_message: str,
        unexpected_message: str,
        bad_request_message: str,
        unauthorized_message: str,
        server_error_prefix: str,
    ) -> SessionAPIResult:
        try:
            with request.urlopen(session_request, timeout=self._timeout_seconds) as response:
                raw_body = response.read().decode("utf-8")
                data = json.loads(raw_body) if raw_body else {}
                if not isinstance(data, dict):
                    return SessionAPIResult(False, unexpected_message)
                return SessionAPIResult(True, success_message, data, status_code=response.status)
        except error.HTTPError as http_error:
            response_body = http_error.read().decode("utf-8")
            detail = HttpErrorParser.extract_detail(response_body)
            match http_error.code:
                case 400:
                    return SessionAPIResult(False, bad_request_message, status_code=http_error.code)
                case 401:
                    return SessionAPIResult(False, unauthorized_message, status_code=http_error.code)
                case 404:
                    return SessionAPIResult(False, detail or "Resource not found.", status_code=http_error.code)
                case 409:
                    return SessionAPIResult(False, detail or "Resource conflict.", status_code=http_error.code)
                case 422:
                    return SessionAPIResult(False, detail or "Invalid request data.", status_code=http_error.code)
                case 500:
                    return SessionAPIResult(
                        False,
                        "Server internal error (500). Please try again later.",
                        status_code=http_error.code,
                    )
                case code if 500 <= code < 600:
                    return SessionAPIResult(
                        False,
                        f"Server error ({code}). Please try again later.",
                        status_code=code,
                    )
                case code:
                    return SessionAPIResult(
                        False,
                        f"{server_error_prefix} ({code}): {detail or 'Request failed with unknown error.'}",
                        status_code=code,
                    )
        except (error.URLError, TimeoutError):
            return SessionAPIResult(False, "Cannot connect to server.")
        except json.JSONDecodeError:
            return SessionAPIResult(False, "Server returned malformed response.")
