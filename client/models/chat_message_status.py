from enum import StrEnum


class ChatMessageStatus(StrEnum):
    SENT = "sent"
    DELIVERED = "delivered"
    READ = "read"

    @property
    def display_text(self) -> str:
        return self.value.capitalize()
