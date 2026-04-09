from __future__ import annotations

from enum import Enum

class MessageDestructTimerOption(Enum):
    OFF = None
    THIRTY_SECONDS = 30
    ONE_MINUTE = 60
    FIVE_MINUTES = 300
    TEN_MINUTES = 600
    ONE_HOUR = 3600
    ONE_DAY = 86400
    ONE_WEEK = 604800

    @property
    def ttl_seconds(self) -> int | None:
        return self.value

    @property
    def label(self) -> str:
        return {
            self.OFF: "Off",
            self.THIRTY_SECONDS: "30 sec",
            self.ONE_MINUTE: "1 min",
            self.FIVE_MINUTES: "5 min",
            self.TEN_MINUTES: "10 min",
            self.ONE_HOUR: "1 hour",
            self.ONE_DAY: "1 day",
            self.ONE_WEEK: "1 week",
        }[self]
