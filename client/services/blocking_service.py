from __future__ import annotations

from collections.abc import Callable

from storage.block_list_store import BlockListStore


class BlockingService:
    def __init__(
        self,
        logged_in_username: str = "",
        block_list_store: BlockListStore | None = None,
    ) -> None:
        self._logged_in_username = logged_in_username
        self._block_list_store = block_list_store or BlockListStore()
        self._blocking_state_update_callbacks: list[Callable[[str, bool], None]] = []

    def all_blocked_usernames(self) -> set[str]:
        return self._block_list_store.all_blocked_usernames(self._logged_in_username)

    def block_username(self, username: str) -> bool:
        if not self._block_list_store.add_blocked_username(self._logged_in_username, username):
            return False
        self._notify_blocking_state_updated(username, True)
        return True

    def unblock_username(self, username: str) -> bool:
        if not self._block_list_store.remove_blocked_username(self._logged_in_username, username):
            return False
        self._notify_blocking_state_updated(username, False)
        return True

    def is_blocked(self, username: str) -> bool:
        return self._block_list_store.is_blocked(self._logged_in_username, username)

    def subscribe_to_blocking_state_updates(self, callback: Callable[[str, bool], None]) -> None:
        if callback not in self._blocking_state_update_callbacks:
            self._blocking_state_update_callbacks.append(callback)

    def _notify_blocking_state_updated(self, username: str, is_blocked: bool) -> None:
        normalized_username = username.strip()
        if not normalized_username:
            return
        for callback in list(self._blocking_state_update_callbacks):
            callback(normalized_username, is_blocked)
