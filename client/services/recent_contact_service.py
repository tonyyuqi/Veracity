from __future__ import annotations

from storage.recent_contact_store import RecentContactStore


class RecentContactService:
    def __init__(
        self,
        logged_in_username: str = "",
        recent_contact_store: RecentContactStore | None = None,
    ) -> None:
        self._logged_in_username = logged_in_username
        self._recent_contact_store = recent_contact_store or RecentContactStore()
        self._recent_contact_usernames: set[str] = set()

    def load_recent_contact_usernames(self) -> None:
        self._recent_contact_usernames = self._recent_contact_store.all_recent_contact_usernames(self._logged_in_username)

    def get_recent_contact_usernames(self, filter_text: str = "") -> set[str]:
        if not filter_text:
            return set(self._recent_contact_usernames)
        return {
            username
            for username in self._recent_contact_usernames
            if filter_text.lower() in username.lower()
        }

    def has_recent_chat(self, username: str) -> bool:
        return username.strip() in self._recent_contact_usernames

    def add_recent_contact_if_missing(self, username: str) -> bool:
        normalized_username = username.strip()
        if not normalized_username or normalized_username in self._recent_contact_usernames:
            return False
        self._recent_contact_store.upsert_recent_contact(self._logged_in_username, normalized_username)
        self._recent_contact_usernames.add(normalized_username)
        return True
