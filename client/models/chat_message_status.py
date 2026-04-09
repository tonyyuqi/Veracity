from enum import StrEnum


class ChatMessageStatus(StrEnum):
    SENT = "sent"
    DELIVERED = "delivered"
    READ = "read"
    REJECTED = "rejected"

    @staticmethod
    def order(status: "ChatMessageStatus") -> int:
        return {
            ChatMessageStatus.SENT: 0,
            ChatMessageStatus.DELIVERED: 1,
            ChatMessageStatus.READ: 2,
            ChatMessageStatus.REJECTED: 3,
        }[status]

    def can_advance_to(self, new_status: "ChatMessageStatus") -> bool:
        return self.order(new_status) > self.order(self)

    @property
    def display_text(self) -> str:
        return self.value.capitalize()
