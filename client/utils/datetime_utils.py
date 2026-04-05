from datetime import datetime


class DatetimeUtils:
    @staticmethod
    def format_timestamp_text_for_chats(sent_at: datetime) -> str:
        return f"{sent_at.strftime('%b %d, %Y')} {sent_at.strftime('%I:%M %p').lstrip('0')}"
