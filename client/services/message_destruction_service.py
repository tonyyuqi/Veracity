from __future__ import annotations

from datetime import datetime

from services.envelope_service import EnvelopeService, ExpiredChatMessageEntry


class MessageDestructionService:
    def __init__(
        self,
        logged_in_username: str = "",
        envelope_service: EnvelopeService | None = None,
    ) -> None:
        self._logged_in_username = logged_in_username
        self._envelope_service = envelope_service or EnvelopeService()

    def get_next_message_expire_at(self, contact_username: str | None = None) -> datetime | None:
        owner_username = self._normalize_owner_username()
        if owner_username is None:
            return None
        return self._envelope_service.get_next_chat_message_expire_at(owner_username, contact_username)

    def delete_expired_messages(
        self,
        now: datetime | None = None,
        contact_username: str | None = None,
    ) -> list[ExpiredChatMessageEntry]:
        owner_username = self._normalize_owner_username()
        if owner_username is None:
            return []
        cleanup_time = now or datetime.now()
        return self._envelope_service.delete_expired_chat_messages(owner_username, cleanup_time, contact_username)

    def _normalize_owner_username(self) -> str | None:
        normalized_username = self._logged_in_username.strip()
        return normalized_username or None
