import json
import base64
from dataclasses import dataclass
from typing import Callable
from urllib import error, request

from network.base_api import BaseAPI
from network.helpers.http_error_parser import HttpErrorParser
from network.packet_stream_client import PacketStreamClient
from storage.access_token_store import AccessTokenStore


@dataclass(frozen=True, slots=True)
class PeerIdentitySnapshot:
    peer_username: str
    peer_device_id: str
    identity_signing_key: bytes
    identity_dh_key: bytes


@dataclass(frozen=True, slots=True)
class ServerRefusedAck:
    reason: str
    peer_identity: PeerIdentitySnapshot | None = None


@dataclass(frozen=True, slots=True)
class SendPacketResult:
    submitted: bool
    server_refused_ack: ServerRefusedAck | None = None


@dataclass(frozen=True, slots=True)
class TrustRecipientDeviceResult:
    is_success: bool
    message: str


class MessagingAPI(BaseAPI):
    def __init__(self, logged_in_username: str = "", base_url: str | None = None, timeout_seconds: float = 8.0) -> None:
        super().__init__(base_url=base_url, timeout_seconds=timeout_seconds)
        self._logged_in_username = logged_in_username
        self._access_token_store = AccessTokenStore()
        self._incoming_packet_callbacks: list[Callable[[str, str], None]] = []
        self._packet_stream_client = PacketStreamClient(
            base_url=self._base_url,
            timeout_seconds=self._timeout_seconds,
            token_provider=self._get_access_token,
            stream_event_handler=self._handle_stream_event,
        )

    def send_packet_to_contact(self, username: str, packet_content: str) -> SendPacketResult:
        if not self._logged_in_username:
            return SendPacketResult(submitted=False)
        access_token = self._access_token_store.get_access_token(self._logged_in_username)
        if not access_token:
            return SendPacketResult(submitted=False)

        payload = json.dumps({
            "recipient": username.strip(),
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
                response.read()
                return SendPacketResult(submitted=True)
        except error.HTTPError as http_error:
            body = http_error.read().decode("utf-8")
            detail = _decode_detail_object(body)
            if http_error.code == 409 and detail is not None and detail.get("code") == "recipient_device_changed":
                return SendPacketResult(
                    submitted=False,
                    server_refused_ack=ServerRefusedAck(
                        reason="recipient_device_changed",
                        peer_identity=_peer_identity_from_mapping(detail),
                    ),
                )
        except (error.URLError, TimeoutError):
            return SendPacketResult(submitted=False)
        return SendPacketResult(submitted=False)

    def trust_recipient_device(self, username: str, device_id: str) -> TrustRecipientDeviceResult:
        if not self._logged_in_username:
            return TrustRecipientDeviceResult(False, "Please log in again.")
        access_token = self._access_token_store.get_access_token(self._logged_in_username)
        if not access_token:
            return TrustRecipientDeviceResult(False, "Please log in again.")

        payload = json.dumps({
            "recipient": username.strip(),
            "device_id": device_id.strip(),
        }).encode("utf-8")
        trust_request = request.Request(
            url=f"{self._base_url}/packets/trust-recipient-device",
            data=payload,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {access_token}",
            },
            method="POST",
        )
        try:
            with request.urlopen(trust_request, timeout=self._timeout_seconds) as response:
                response.read()
                return TrustRecipientDeviceResult(True, "Recipient device trusted.")
        except error.HTTPError as http_error:
            detail = HttpErrorParser.extract_detail(http_error.read().decode("utf-8"))
            return TrustRecipientDeviceResult(False, detail or "Failed to trust recipient device.")
        except (error.URLError, TimeoutError):
            return TrustRecipientDeviceResult(False, "Cannot connect to server.")

    def subscribe_incoming_packet_callback(self, callback: Callable[[str, str], None]) -> None:
        if callback in self._incoming_packet_callbacks:
            return
        self._incoming_packet_callbacks.append(callback)

    def start_receiving_from_server(self) -> None:
        if not self._logged_in_username:
            return
        self._packet_stream_client.start()

    def stop_receiving_from_server(self) -> None:
        self._packet_stream_client.stop()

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


def _decode_detail_object(response_body: str) -> dict[str, object] | None:
    raw = HttpErrorParser._decode_json(response_body)
    if raw is None:
        return None
    detail = raw.get("detail")
    return detail if isinstance(detail, dict) else None


def _peer_identity_from_mapping(data: dict[str, object]) -> PeerIdentitySnapshot | None:
    peer_username = str(data.get("peer", "")).strip()
    peer_device_id = str(data.get("device_id", "")).strip()
    signing_key = data.get("identity_signing_key")
    dh_key = data.get("identity_dh_key")
    if not peer_username or not peer_device_id or not isinstance(signing_key, str) or not isinstance(dh_key, str):
        return None
    try:
        return PeerIdentitySnapshot(
            peer_username=peer_username,
            peer_device_id=peer_device_id,
            identity_signing_key=base64.b64decode(signing_key),
            identity_dh_key=base64.b64decode(dh_key),
        )
    except Exception:
        return None
