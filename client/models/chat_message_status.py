from enum import StrEnum


class ChatMessageStatus(StrEnum):
    SENT = "sent"
    SEND_FAILED = "send_failed"
    DELIVERED = "delivered"
    READ = "read"
    REJECTED = "rejected"
    SERVER_REFUSED = "server_refused"

    @staticmethod
    def order(status: "ChatMessageStatus") -> int:
        return {
            ChatMessageStatus.SENT: 0,
            ChatMessageStatus.SEND_FAILED: 1,
            ChatMessageStatus.DELIVERED: 2,
            ChatMessageStatus.READ: 3,
            ChatMessageStatus.REJECTED: 4,
            ChatMessageStatus.SERVER_REFUSED: 5,
        }[status]

    def can_advance_to(self, new_status: "ChatMessageStatus") -> bool:
        return self.order(new_status) > self.order(self)

    @classmethod
    def is_refused_status(cls, status: "ChatMessageStatus") -> bool:
        return status in {
            cls.SEND_FAILED,
            cls.REJECTED,
            cls.SERVER_REFUSED,
        }

    @property
    def display_text(self) -> str:
        if self is ChatMessageStatus.SEND_FAILED:
            return "Send failed"
        if self is ChatMessageStatus.SERVER_REFUSED:
            return "Server refused"
        return self.value.capitalize()
