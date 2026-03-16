from datetime import timedelta


class _Configs:
    CHAT_TIMESTAMP_INSERTION_THRESHOLD = timedelta(minutes=10)


Configs = _Configs()
