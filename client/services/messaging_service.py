from datetime import datetime
from typing import Callable

from configs import Configs
from network.messaging_api import MessagingAPI
from models.message_destruct_timer_option import MessageDestructTimerOption
from utils.datetime_utils import DatetimeUtils


class MessagingService:
    def __init__(self, messaging_api: MessagingAPI = None) -> None:
        self.messaging_api = messaging_api or MessagingAPI()
        self._selected_contact_username = ""
        self._self_destruct_timer_option_by_username: dict[str, MessageDestructTimerOption] = {}
        self._message_destruct_timer_update_callbacks: list[Callable[[str, MessageDestructTimerOption], None]] = []
        self.messaging_api.subscribe_message_destruct_timer_callback(self._handle_message_destruct_timer_update_from_server)

    def get_recent_contact_usernames(self, filter_text: str = "") -> list[str]:
        # TODO: get recent contacts from local database AND server
        conversation_data = self.messaging_api.request_conversation_data_from_server()
        normalized_filter = filter_text.lower()
        if not normalized_filter or normalized_filter.isspace():
            return list(conversation_data.keys())

        filtered_usernames: list[str] = []
        for username, contact_payload in conversation_data.items():
            if not isinstance(contact_payload, dict):
                continue
            contact_name = str(contact_payload.get("name", username))
            if (
                normalized_filter in username.lower()
                or normalized_filter in contact_name.lower()
            ):
                filtered_usernames.append(username)
        return filtered_usernames

    def select_contact_by_username(self, username: str) -> None:
        if self.messaging_api.request_has_contact_from_server(username):
            self._selected_contact_username = username

    def get_selected_contact_username(self) -> str:
        return self._selected_contact_username

    def get_friend_requests(self) -> list[str]:
        # TODO: get friend requests from local database AND server
        return self.messaging_api.request_friend_requests_from_server()

    def can_send_message(self, message_text: str) -> bool:
        return bool(message_text) and not message_text.isspace()

    def get_selected_contact_name(self) -> str:
        # TODO: fetch selected conversation title from local database AND server
        return self.get_contact_name_by_username(self._selected_contact_username)

    def get_contact_name_by_username(self, username: str) -> str:
        conversation = self.messaging_api.request_contact_conversation_by_username_from_server(username)
        if conversation:
            return str(conversation.get("name", username))
        return username

    def get_selected_contact_last_seen_at(self) -> datetime:
        # TODO: fetch selected contact last-seen datetime from local database AND server
        return datetime.now()

    def get_selected_contact_chat_items(self) -> list[dict[str, object]]:
        # TODO: fetch selected conversation messages from local database AND server
        conversation = self.messaging_api.request_contact_conversation_by_username_from_server(self._selected_contact_username)
        items = conversation.get("items", [])
        if isinstance(items, list):
            message_related_items = [
                dict(item)
                for item in items
                if isinstance(item, dict) and str(item.get("type", "")) in {"message", "system_mark"}
            ]
            return self._build_chat_items_with_timestamps(message_related_items)
        return []

    def _build_chat_items_with_timestamps(self, messages: list[dict[str, object]]) -> list[dict[str, object]]:
        chat_items: list[dict[str, object]] = []
        previous_sent_at: datetime | None = None

        for message in messages:
            # NOTE: both "message" and "system_mark" items are timestamped in this shared flow.
            current_sent_at = DatetimeUtils.parse_iso_datetime_or_none(str(message.get("sent_at", "")))
            if previous_sent_at is None and current_sent_at is not None:
                chat_items.append({
                    "type": "timestamp",
                    "text": DatetimeUtils.format_timestamp_text_for_chats(current_sent_at)
                })

            if (
                previous_sent_at is not None
                and current_sent_at is not None
                and current_sent_at - previous_sent_at >= Configs.CHAT_TIMESTAMP_INSERTION_THRESHOLD
            ):
                chat_items.append({
                    "type": "timestamp",
                    "text": DatetimeUtils.format_timestamp_text_for_chats(current_sent_at)
                })

            chat_items.append(message)
            if current_sent_at is not None:
                previous_sent_at = current_sent_at

        return chat_items

    def send_message_to_selected_contact(self, message_text: str) -> None:
        # TODO: real message sending service
        if not self.can_send_message(message_text):
            return
        self.messaging_api.request_send_message_to_contact_on_server(self._selected_contact_username, message_text)

    def set_self_destruct_timer_option_for_selected_contact(self, selected_option: MessageDestructTimerOption) -> None:
        if not self._selected_contact_username:
            return
        current_option = self._self_destruct_timer_option_by_username.get(
            self._selected_contact_username,
            MessageDestructTimerOption.OFF,
        )
        if selected_option == current_option:
            return
        self._self_destruct_timer_option_by_username[self._selected_contact_username] = selected_option
        mark_text = f"Self-destruct timer changed to {selected_option.label}"
        self.messaging_api.request_append_system_mark_to_contact_on_server(self._selected_contact_username, mark_text)

    def get_self_destruct_timer_option_for_selected_contact(self) -> MessageDestructTimerOption:
        if not self._selected_contact_username:
            return MessageDestructTimerOption.OFF
        return self._self_destruct_timer_option_by_username.get(
            self._selected_contact_username,
            MessageDestructTimerOption.OFF,
        )

    def subscribe_to_incoming_messages(self, callback: Callable[[str, dict[str, object]], None]) -> None:
        self.messaging_api.subscribe_incoming_message_callback(callback)

    def subscribe_to_message_status_updates(self, callback: Callable[[str, str], None]) -> None:
        self.messaging_api.subscribe_message_status_callback(callback)

    def subscribe_to_message_destruct_timer_updates(self, callback: Callable[[str, MessageDestructTimerOption], None]) -> None:
        if callback in self._message_destruct_timer_update_callbacks:
            return
        self._message_destruct_timer_update_callbacks.append(callback)

    def _handle_message_destruct_timer_update_from_server(self, username: str, option: MessageDestructTimerOption) -> None:
        self._self_destruct_timer_option_by_username[username] = option
        for callback in list(self._message_destruct_timer_update_callbacks):
            callback(username, option)

    def start_receiving_incoming_messages(self) -> None:
        self.messaging_api.start_receiving_incoming_messages()
