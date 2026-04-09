import logging
import threading
import time
from collections.abc import Callable
from urllib.parse import urlencode, urlparse, urlunparse

import websocket  # pyright: ignore[reportMissingImports]

logger = logging.getLogger(__name__)


class PacketStreamClient:
    def __init__(
        self,
        base_url: str,
        timeout_seconds: float,
        token_provider: Callable[[], str],
        stream_event_handler: Callable[[str], None],
        heartbeat_interval_seconds: float = 20.0,
        socket_poll_interval_seconds: float = 1.0,
        max_reconnect_backoff_seconds: float = 8.0,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._timeout_seconds = timeout_seconds
        self._token_provider = token_provider
        self._stream_event_handler = stream_event_handler
        self._heartbeat_interval_seconds = heartbeat_interval_seconds
        self._socket_poll_interval_seconds = socket_poll_interval_seconds
        self._max_reconnect_backoff_seconds = max_reconnect_backoff_seconds

        self._receive_thread: threading.Thread | None = None
        self._stop_receive_event = threading.Event()
        self._connection_lock = threading.Lock()
        self._active_connection = None

    def start(self) -> None:
        if self._receive_thread is not None and self._receive_thread.is_alive():
            return
        self._stop_receive_event.clear()
        self._receive_thread = threading.Thread(
            target=self._run_receive_loop,
            name="packet-stream-receiver",
            daemon=True,
        )
        self._receive_thread.start()

    def stop(self) -> None:
        self._stop_receive_event.set()
        with self._connection_lock:
            ws_connection = self._active_connection
        if ws_connection is not None:
            try:
                ws_connection.close()
            except Exception:
                pass

    def _run_receive_loop(self) -> None:
        reconnect_backoff_seconds = 1.0
        while not self._stop_receive_event.is_set():
            access_token = self._token_provider()
            if not access_token:
                time.sleep(reconnect_backoff_seconds)
                reconnect_backoff_seconds = min(
                    reconnect_backoff_seconds * 2,
                    self._max_reconnect_backoff_seconds,
                )
                continue

            ws_url = self._build_packet_stream_url(access_token)
            ws_connection = None
            try:
                ws_connection = websocket.create_connection(ws_url, timeout=self._timeout_seconds)
                with self._connection_lock:
                    self._active_connection = ws_connection
                ws_connection.settimeout(self._socket_poll_interval_seconds)
                reconnect_backoff_seconds = 1.0
                last_heartbeat_time = time.monotonic()

                while not self._stop_receive_event.is_set():
                    now = time.monotonic()
                    if now - last_heartbeat_time >= self._heartbeat_interval_seconds:
                        ws_connection.send("ping")
                        last_heartbeat_time = now

                    try:
                        raw_event = ws_connection.recv()
                    except websocket.WebSocketTimeoutException:
                        continue

                    if raw_event is None:
                        break

                    if isinstance(raw_event, bytes):
                        try:
                            raw_event = raw_event.decode("utf-8")
                        except UnicodeDecodeError:
                            continue

                    if not isinstance(raw_event, str):
                        continue
                    self._stream_event_handler(raw_event)
            except Exception as exc:
                logger.warning("packet_stream.connection_error: %s", exc)
            finally:
                with self._connection_lock:
                    if self._active_connection is ws_connection:
                        self._active_connection = None
                if ws_connection is not None:
                    try:
                        ws_connection.close()
                    except Exception:
                        pass

            if self._stop_receive_event.is_set():
                break

            time.sleep(reconnect_backoff_seconds)
            reconnect_backoff_seconds = min(
                reconnect_backoff_seconds * 2,
                self._max_reconnect_backoff_seconds,
            )

    def _build_packet_stream_url(self, token: str) -> str:
        parsed = urlparse(self._base_url)
        ws_scheme = "wss" if parsed.scheme == "https" else "ws"
        base_path = parsed.path.rstrip("/")
        stream_path = f"{base_path}/ws/packets" if base_path else "/ws/packets"
        query = urlencode({"token": token})
        return urlunparse((ws_scheme, parsed.netloc, stream_path, "", query, ""))
