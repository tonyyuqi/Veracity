import json
from dataclasses import dataclass
from typing import Callable
from urllib import error, request

from models.chat_message_status import ChatMessageStatus
from network.base_api import BaseAPI
from network.packet_stream_client import PacketStreamClient
from storage.access_token_store import AccessTokenStore


@dataclass(frozen=True, slots=True)
class SendPacketResult:
    submitted: bool
    delivered: bool


class MessagingAPI(BaseAPI):
    def __init__(self, logged_in_username: str = "", base_url: str | None = None, timeout_seconds: float = 8.0) -> None:
        super().__init__(base_url=base_url, timeout_seconds=timeout_seconds)
        self._logged_in_username = logged_in_username
        self._access_token_store = AccessTokenStore()
        self._incoming_packet_callbacks: list[Callable[[str, str], None]] = []
        self._message_status_callbacks: list[Callable[[str, ChatMessageStatus], None]] = []
        self._packet_stream_client = PacketStreamClient(
            base_url=self._base_url,
            timeout_seconds=self._timeout_seconds,
            token_provider=self._get_access_token,
            stream_event_handler=self._handle_stream_event,
        )

    def request_conversation_data_from_server(self) -> dict[str, dict[str, object]]:
        pass

    def request_contact_usernames_from_server(self) -> list[str]:
        pass

    def request_friend_requests_from_server(self) -> list[str]:
        pass

    def request_contact_messages_by_username_from_server(self, username: str) -> list[dict[str, object]]:
        pass

    def create_recent_chat_for_contact_if_not_exists(self, username: str) -> None:
        pass

    def send_packet_to_contact(self, username: str, packet_content: str) -> SendPacketResult:
        if not self._logged_in_username:
            return SendPacketResult(submitted=False, delivered=False)
        access_token = self._access_token_store.get_access_token(self._logged_in_username)
        if not access_token:
            return SendPacketResult(submitted=False, delivered=False)

        payload = json.dumps({
            "sender": username.strip(),
            "payload": packet_content,
        }).encode("utf-8")
        send_request = request.Request(
            url=f"{self._base_url}/packets/send",
            data=payload,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {access_token}",
            },
            method="POST",
        )
        try:
            with request.urlopen(send_request, timeout=self._timeout_seconds) as response:
                response_payload = json.loads(response.read().decode("utf-8"))
                delivered = bool(response_payload.get("delivered", False))
                return SendPacketResult(submitted=True, delivered=delivered)
        except (error.HTTPError, error.URLError, TimeoutError):
            return SendPacketResult(submitted=False, delivered=False)

    def subscribe_incoming_packet_callback(self, callback: Callable[[str, str], None]) -> None:
        if callback in self._incoming_packet_callbacks:
            return
        self._incoming_packet_callbacks.append(callback)

    def subscribe_message_status_callback(self, callback: Callable[[str, ChatMessageStatus], None]) -> None:
        if callback in self._message_status_callbacks:
            return
        self._message_status_callbacks.append(callback)

    def start_receiving_from_server(self) -> None:
        if not self._logged_in_username:
            return
        self._packet_stream_client.start()

    def _get_access_token(self) -> str:
        return self._access_token_store.get_access_token(self._logged_in_username) or ""

    def _handle_stream_event(self, raw_event: str) -> None:
        try:
            envelope = json.loads(raw_event)
        except json.JSONDecodeError:
            return

        if not isinstance(envelope, dict):
            return

        payload = envelope.get("payload")
        if not isinstance(payload, str) or not payload:
            return

        sender_username = str(envelope.get("sender", "")).strip()
        if not sender_username:
            return

        for callback in list(self._incoming_packet_callbacks):
            callback(sender_username, payload)
