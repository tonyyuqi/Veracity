from datetime import datetime


class DatetimeUtils:
    @staticmethod
    def format_timestamp_text_for_chats(sent_at: datetime) -> str:
        return f"{sent_at.strftime('%b %d, %Y')} {sent_at.strftime('%I:%M %p').lstrip('0')}"

    @staticmethod
    def parse_iso_datetime_or_none(date_text: str) -> datetime | None:
        if not date_text or date_text.isspace():
            return None
        try:
            return datetime.fromisoformat(date_text)
        except ValueError:
            return None
