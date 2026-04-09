from __future__ import annotations


class ChatProtocol:
    def __init__(self, logged_in_username: str) -> None:
        self._logged_in_username = logged_in_username

    def chat_id(self, peer_username: str) -> str:
        return ":".join(sorted([self._logged_in_username, peer_username]))
