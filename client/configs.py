from datetime import timedelta


class _Configs:
    CHAT_TIMESTAMP_INSERTION_THRESHOLD = timedelta(minutes=10)
    CHAT_PAGE_SIZE = 50


Configs = _Configs()
