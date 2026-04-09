from __future__ import annotations

from dataclasses import dataclass

from network.users_api import UsersAPI
from storage.access_token_store import AccessTokenStore


@dataclass(frozen=True)
class UserLookupResult:
    """
    Result of resolving whether a typed username maps to a real account.

    `is_success` answers whether the lookup request itself completed
    successfully. `exists` is meaningful only when `is_success` is true.
    """

    is_success: bool
    message: str
    exists: bool | None = None
    username: str | None = None


class UserLookupService:
    def __init__(
        self,
        logged_in_username: str = "",
        users_api: UsersAPI | None = None,
        token_store: AccessTokenStore | None = None,
    ) -> None:
        self._logged_in_username = logged_in_username.strip()
        self._users_api = users_api or UsersAPI()
        self._token_store = token_store or AccessTokenStore()

    def lookup_existing_user(self, username: str) -> UserLookupResult:
        canonical_username = username.strip().lower()
        if not canonical_username:
            return UserLookupResult(False, "Username is required.")
        if not self._logged_in_username:
            return UserLookupResult(False, "No active session.")

        access_token = self._token_store.get_access_token(self._logged_in_username)
        if not access_token:
            return UserLookupResult(False, "No active session.")

        api_result = self._users_api.request_user_existence(access_token, canonical_username)
        resolved_username = api_result.username or canonical_username
        if not api_result.is_success:
            return UserLookupResult(False, api_result.message, username=resolved_username)

        return UserLookupResult(
            True,
            "User lookup succeeded.",
            exists=api_result.exists,
            username=resolved_username,
        )
