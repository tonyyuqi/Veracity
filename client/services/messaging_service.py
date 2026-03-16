class MessagingService:
    def __init__(self) -> None:
        self._conversation_relation_json: dict[str, dict[str, object]] = {
            "Alice": {
                "subtitle": "Today 10:56 AM",
                "items": [
                    {"type": "timestamp", "text": "Feb 14, 2012 10:56 AM"},
                    {
                        "type": "message",
                        "text": "Great. Made it to the beach yet?",
                        "is_outgoing": True,
                    },
                    {"type": "message", "text": "Yep! It's great", "is_outgoing": False},
                    {"type": "message", "text": "Nice. Have fun!", "is_outgoing": True},
                    {"type": "message", "text": "Wish you were here", "is_outgoing": False},
                ],
            },
            "Bob": {
                "subtitle": "Yesterday",
                "items": [
                    {"type": "timestamp", "text": "Yesterday 8:30 PM"},
                    {"type": "message", "text": "Dinner tonight?", "is_outgoing": False},
                    {"type": "message", "text": "Sure, see you at 7.", "is_outgoing": True},
                ],
            },
            "Carol": {
                "subtitle": "Mon",
                "items": [
                    {"type": "timestamp", "text": "Mon 2:12 PM"},
                    {"type": "message", "text": "Can you review my draft?", "is_outgoing": False},
                ],
            },
            "David": {"subtitle": "Sun", "items": []},
            "Eva": {"subtitle": "Sat", "items": []},
            "Frank": {"subtitle": "Fri", "items": []},
        }
        self._selected_contact = "Alice"

    def get_recent_contacts(self, filter_text: str = "") -> list[str]:
        # TODO: get recent contacts from local database AND server
        recent_contacts = list(self._conversation_relation_json.keys())

        normalized_filter = filter_text.strip().lower()
        if not normalized_filter:
            return list(recent_contacts)
        return [
            contact_name
            for contact_name in recent_contacts
            if normalized_filter in contact_name.lower()
        ]

    def select_contact(self, contact_name: str) -> None:
        if contact_name in self._conversation_relation_json:
            self._selected_contact = contact_name

    def get_selected_contact(self) -> str:
        return self._selected_contact

    def get_friend_requests(self) -> list[str]:
        # TODO: get friend requests from local database AND server
        return [
            "Grace sent you a friend request",
            "Henry sent you a friend request",
            "Ivy sent you a friend request",
            "Jack sent you a friend request",
        ]

    def can_send_message(self, message_text: str) -> bool:
        return bool(message_text.strip())

    def get_active_chat_header(self) -> tuple[str, str]:
        # TODO: fetch selected conversation metadata from local database AND server
        conversation = self._conversation_relation_json.get(self._selected_contact, {})
        subtitle = str(conversation.get("subtitle", ""))
        return (self._selected_contact, subtitle)

    def get_active_chat_items(self) -> list[dict[str, object]]:
        # TODO: fetch selected conversation messages from local database AND server
        conversation = self._conversation_relation_json.get(self._selected_contact, {})
        items = conversation.get("items", [])
        if isinstance(items, list):
            return [dict(item) for item in items if isinstance(item, dict)]
        return []

    def send_message_to_selected_contact(self, message_text: str) -> None:
        # TODO: real messsage sending service
        if not self.can_send_message(message_text):
            return
        conversation = self._conversation_relation_json.get(self._selected_contact)
        if conversation is None:
            return
        items = conversation.get("items")
        if not isinstance(items, list):
            return
        items.append(
            {
                "type": "message",
                "text": message_text.strip(),
                "is_outgoing": True,
            }
        )
