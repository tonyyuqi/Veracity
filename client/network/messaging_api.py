import uuid
from copy import deepcopy
from datetime import datetime
from typing import Callable

from PySide6.QtCore import QTimer  # pyright: ignore[reportMissingImports]

try:
    from mock_data.mock_chat_data import MOCK_CHAT_DATA
except ImportError:
    MOCK_CHAT_DATA = {}

try:
    from mock_data.incoming_message_templates_json import MOCK_INCOMING_MESSAGE_TEMPLATES_BY_CONTACT
except ImportError:
    MOCK_INCOMING_MESSAGE_TEMPLATES_BY_CONTACT = {}

try:
    from mock_data.friend_request_json import MOCK_FRIEND_REQUESTS
except ImportError:
    MOCK_FRIEND_REQUESTS = []


class MessagingAPI:
    def __init__(self) -> None:
        # MARK: currently simulate server-side conversation store.
        # TODO: real messaging APIs.
        self._conversation_data_by_username: dict[str, dict[str, object]] = deepcopy(MOCK_CHAT_DATA)
        self._next_contact_index = 0
        self._next_message_index_by_contact: dict[str, int] = {}
        self._new_message_callbacks: list[Callable[[str, dict[str, object]], None]] = []
        self._message_status_callbacks: list[Callable[[str, str], None]] = []
        self._message_destruct_timer_callbacks: list[Callable[[str, int | None], None]] = []
        self._server_push_timer: QTimer | None = None
        self._incoming_message_templates_by_contact: dict[str, list[str]] = dict(MOCK_INCOMING_MESSAGE_TEMPLATES_BY_CONTACT)

    # TODO: implement this method when real APIs are implemented
    def request_conversation_data_from_server(self) -> dict[str, dict[str, object]]:
        return deepcopy(self._conversation_data_by_username)

    # TODO: implement this method when real APIs are implemented
    def request_contact_conversation_by_username_from_server(self, username: str) -> dict[str, object]:
        conversation = self._conversation_data_by_username.get(username, {})
        if not isinstance(conversation, dict):
            return {}
        return deepcopy(conversation)

    # TODO: implement this method when real APIs are implemented
    def request_contact_usernames_from_server(self) -> list[str]:
        return list(self._conversation_data_by_username.keys())

    # TODO: implement this method when real APIs are implemented
    def request_friend_requests_from_server(self) -> list[str]:
        return list(MOCK_FRIEND_REQUESTS)

    # TODO: implement this method when real APIs are implemented
    def request_contact_messages_by_username_from_server(self, username: str) -> list[dict[str, object]]:
        conversation = self._conversation_data_by_username.get(username, {})
        if not isinstance(conversation, dict):
            return []
        items = conversation.get("items")
        if not isinstance(items, list):
            return []
        return [dict(item) for item in items if isinstance(item, dict)]

    def request_has_contact_from_server(self, username: str) -> bool:
        return username in self._conversation_data_by_username

    def request_contacts_unread_counts_from_server(self, contact_usernames: list[str]) -> dict[str, int]:
        unread_counts: dict[str, int] = {}
        for username in contact_usernames:
            conversation = self._conversation_data_by_username.get(username, {})
            if not isinstance(conversation, dict):
                unread_counts[username] = 0
                continue
            items = conversation.get("items")
            if not isinstance(items, list):
                unread_counts[username] = 0
                continue
            unread_count = 0
            for item in items:
                if not isinstance(item, dict):
                    continue
                if item.get("type") != "message":
                    continue
                if bool(item.get("is_outgoing", False)):
                    continue
                is_seen = bool(item.get("is_seen", False))
                status = str(item.get("status", ""))
                if is_seen or status == "Read":
                    continue
                unread_count += 1
            unread_counts[username] = unread_count
        return unread_counts

    # TODO: DELETE this method when local chat data database are implemented
    def create_recent_chat_for_contact_if_not_exists(self, username: str) -> None:
        normalized = username.strip()
        if not normalized or normalized in self._conversation_data_by_username:
            return
        self._conversation_data_by_username[normalized] = {"name": normalized, "items": []}

    # TODO: implement this method when real APIs are implemented
    def request_send_message_to_contact_on_server(self, username: str, message_text: str) -> None:
        conversation = self._conversation_data_by_username.get(username)
        if not isinstance(conversation, dict):
            return

        items = conversation.get("items")
        if not isinstance(items, list):
            return

        message_id = str(uuid.uuid4())
        items.append({
            "message_id": message_id,
            "type": "message",
            "text": message_text,
            "is_outgoing": True,
            "sent_at": datetime.now().replace(microsecond=0).isoformat(),
        })
        self._simulate_read_receipt(message_id)

    # TODO: implement this method when real APIs are implemented
    def request_append_destruct_timer_update_to_contact_on_server(self, username: str, ttl: int | None) -> None:
        conversation = self._conversation_data_by_username.get(username)
        if not isinstance(conversation, dict):
            return

        items = conversation.get("items")
        if not isinstance(items, list):
            return

        items.append({
            "type": "destruct_timer_update",
            "ttl": ttl,
            "sent_at": datetime.now().replace(microsecond=0).isoformat(),
        })

    def subscribe_incoming_message_callback(self, callback: Callable[[str, dict[str, object]], None]) -> None:
        if callback in self._new_message_callbacks:
            return
        self._new_message_callbacks.append(callback)

    def subscribe_message_status_callback(self, callback: Callable[[str, str], None]) -> None:
        if callback in self._message_status_callbacks:
            return
        self._message_status_callbacks.append(callback)

    def subscribe_message_destruct_timer_callback(self, callback: Callable[[str, int | None], None]) -> None:
        if callback in self._message_destruct_timer_callbacks:
            return
        self._message_destruct_timer_callbacks.append(callback)

    # TODO: replace this simulation helper when real socket events are wired.
    def simulate_message_destruct_timer_update(self, username: str, ttl: int | None) -> None:
        if username not in self._conversation_data_by_username:
            return
        for callback in list(self._message_destruct_timer_callbacks):
            callback(username, ttl)

    # TODO: delete this method when real APIs are implemented
    def _simulate_read_receipt(self, message_id: str) -> None:
        QTimer.singleShot(1000, lambda mid=message_id: self._dispatch_message_status_callbacks(mid, "Read"))

    def _dispatch_message_status_callbacks(self, message_id: str, status: str) -> None:
        self._simulation_update_message_status_in_store(message_id, status)
        for callback in list(self._message_status_callbacks):
            callback(message_id, status)

    # TODO: delete this method when real APIs are implemented
    def _simulation_update_message_status_in_store(self, message_id: str, status: str) -> None:
        for conversation in self._conversation_data_by_username.values():
            if not isinstance(conversation, dict):
                continue
            items = conversation.get("items")
            if not isinstance(items, list):
                continue
            for item in items:
                if isinstance(item, dict) and item.get("message_id") == message_id:
                    item["status"] = status
                    return

    # TODO: re-implement this method when real APIs are implemented
    def start_receiving_incoming_messages(self) -> None:
        if self._server_push_timer is None:
            self._server_push_timer = QTimer()
            self._server_push_timer.timeout.connect(self._push_next_incoming_message)
        if self._server_push_timer.isActive():
            return
        self._server_push_timer.start(1000)

    # TODO: re-implement this method when real APIs are implemented
    def _push_next_incoming_message(self) -> None:
        username, message = self._simulation_append_next_incoming_message()
        if not username:
            return
        for callback in list(self._new_message_callbacks):
            callback(username, dict(message))

    # TODO: delete this method when real APIs are implemented
    def _simulation_append_next_incoming_message(self) -> tuple[str, dict[str, object]]:

        contact_usernames = self.request_contact_usernames_from_server()
        if not contact_usernames:
            return "", {}

        username = contact_usernames[self._next_contact_index % len(contact_usernames)]
        self._next_contact_index += 1
        conversation = self._conversation_data_by_username.get(username)
        if not isinstance(conversation, dict):
            return "", {}
        items = conversation.get("items")
        if not isinstance(items, list):
            return "", {}

        templates = self._incoming_message_templates_by_contact.get(username, ["Ping", "Hi", "Let's sync later."])
        next_message_index = self._next_message_index_by_contact.get(username, 0)
        message_text = templates[next_message_index % len(templates)]
        self._next_message_index_by_contact[username] = next_message_index + 1

        new_message: dict[str, object] = {
            "message_id": str(uuid.uuid4()),
            "type": "message",
            "text": message_text,
            "is_outgoing": False,
            "sent_at": datetime.now().replace(microsecond=0).isoformat(),
        }
        items.append(new_message)
        return username, new_message
