from enum import Enum


class MessageDestructTimerOption(Enum):
    OFF = ("Off", None)
    ONE_MINUTE = ("1 min", 60)
    FIVE_MINUTES = ("5 min", 5 * 60)
    ONE_HOUR = ("1 hour", 60 * 60)
    ONE_DAY = ("1 day", 24 * 60 * 60)
    ONE_WEEK = ("1 week", 7 * 24 * 60 * 60)

    def __init__(self, label: str, ttl_seconds: int | None) -> None:
        self._label = label
        self._ttl_seconds = ttl_seconds

    @property
    def label(self) -> str:
        return self._label

    @property
    def ttl_seconds(self) -> int | None:
        return self._ttl_seconds

    @classmethod
    def from_ttl_seconds(cls, ttl_seconds: int | None) -> "MessageDestructTimerOption":
        for option in cls:
            if option.ttl_seconds == ttl_seconds:
                return option
        return cls.OFF
