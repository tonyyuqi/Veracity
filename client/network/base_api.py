import os


class BaseAPI:
    def __init__(self, base_url: str | None = None, timeout_seconds: float = 8.0) -> None:
        env_base_url = os.environ.get("VERACITY_SERVER_URL", "")
        self._base_url = (base_url or env_base_url or "http://127.0.0.1:8000").rstrip("/")
        self._timeout_seconds = timeout_seconds
