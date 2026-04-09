import json
from dataclasses import dataclass
from typing import TypedDict
from urllib import error, parse, request

from network.base_api import BaseAPI
from network.helpers.http_error_parser import HttpErrorParser


class UserExistenceResponseData(TypedDict):
    username: str
    exists: bool


@dataclass(frozen=True)
class UserExistenceAPIResult:
    is_success: bool
    message: str
    exists: bool | None = None
    username: str | None = None


class UsersAPI(BaseAPI):
    def request_user_existence(self, access_token: str, username: str) -> UserExistenceAPIResult:
        encoded_username = parse.quote(username, safe="")
        existence_request = request.Request(
            url=f"{self._base_url}/users/exists?username={encoded_username}",
            headers={"Authorization": f"Bearer {access_token}"},
            method="GET",
        )

        try:
            with request.urlopen(existence_request, timeout=self._timeout_seconds) as response:
                raw_body = response.read().decode("utf-8")
                data = json.loads(raw_body) if raw_body else {}
                if not isinstance(data, dict):
                    return UserExistenceAPIResult(False, "Unexpected user lookup response.")

                resolved_username = data.get("username")
                exists = data.get("exists")
                if not isinstance(resolved_username, str) or not isinstance(exists, bool):
                    return UserExistenceAPIResult(False, "Unexpected user lookup response.")

                return UserExistenceAPIResult(
                    True,
                    "User lookup succeeded.",
                    exists=exists,
                    username=resolved_username,
                )
        except error.HTTPError as http_error:
            response_body = http_error.read().decode("utf-8")
            detail = HttpErrorParser.extract_detail(response_body)
            match http_error.code:
                case 401:
                    return UserExistenceAPIResult(False, "Session expired or invalid.")
                case 422:
                    return UserExistenceAPIResult(False, detail or "Invalid username.")
                case 500:
                    return UserExistenceAPIResult(False, "Server internal error (500). Please try again later.")
                case code if 500 <= code < 600:
                    return UserExistenceAPIResult(False, f"Server error ({code}). Please try again later.")
                case code:
                    return UserExistenceAPIResult(
                        False,
                        f"User lookup failed ({code}): {detail or 'Request failed with unknown error.'}",
                    )
        except (error.URLError, TimeoutError):
            return UserExistenceAPIResult(False, "Cannot connect to server.")
        except json.JSONDecodeError:
            return UserExistenceAPIResult(False, "Server returned malformed response.")
