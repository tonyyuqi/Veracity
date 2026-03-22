from protocol.messaging_protocol import MessagingProtocol


class ContactsService:
    def __init__(self, logged_in_username: str = "", protocol: MessagingProtocol = None) -> None:
        self._protocol = protocol or MessagingProtocol(logged_in_username)

    def get_friend_requests(self) -> list[str]:
        return self._protocol.get_friend_requests()

    def get_contact_usernames(self) -> list[str]:
        return self._protocol.get_contact_usernames()
