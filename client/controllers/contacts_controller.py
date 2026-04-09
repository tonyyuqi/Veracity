from collections.abc import Callable

from gui.main_window import MainWindow
from gui.main_window_components.contact_related_list import (
    ContactRelatedListItemType,
    MainWindowEmptyContactRelatedDetailWidget,
)
from gui.main_window_components.blocked_contact_detail import MainWindowBlockedContactDetailWidget
from gui.main_window_components.contact_detail import MainWindowContactDetailWidget
from gui.main_window_components.friend_request_detail import (
    MainWindowFriendRequestReceiverDetailWidget,
    MainWindowFriendRequestSenderDetailWidget,
)
from models.pending_peer_relationship_state import PendingPeerRelationshipState
from services.blocking_service import BlockingService
from services.contacts_service import ContactsService
from services.friend_request_service import FriendRequestService, PendingPeerRelationshipStateUpdate


class ContactsController:
    def __init__(
        self,
        logged_in_username: str = "",
        contacts_service: ContactsService | None = None,
        friend_request_service: FriendRequestService | None = None,
        blocking_service: BlockingService | None = None,
        open_chat_for_contact_handler: Callable[[str], None] | None = None,
    ) -> None:
        self.contacts_service = contacts_service or ContactsService(logged_in_username=logged_in_username)
        self.friend_request_service = friend_request_service or FriendRequestService(
            logged_in_username=logged_in_username,
            contacts_service=self.contacts_service,
        )
        self.blocking_service = blocking_service or BlockingService(logged_in_username=logged_in_username)
        self.main_window: MainWindow | None = None
        self._open_chat_for_contact_handler = open_chat_for_contact_handler
        self._empty_contact_related_detail = MainWindowEmptyContactRelatedDetailWidget()
        self._contact_detail = MainWindowContactDetailWidget()
        self._blocked_contact_detail = MainWindowBlockedContactDetailWidget()
        self._friend_request_receiver_detail = MainWindowFriendRequestReceiverDetailWidget()
        self._friend_request_sender_detail = MainWindowFriendRequestSenderDetailWidget()
        self._contact_detail.bind_send_messages_clicked(self._handle_message_clicked)
        self._contact_detail.bind_block_contact_clicked(self._handle_toggle_block_clicked)
        self._blocked_contact_detail.bind_toggle_block_clicked(self._handle_toggle_block_clicked)
        self._friend_request_receiver_detail.bind_open_chat_clicked(self._handle_message_clicked)
        self._friend_request_receiver_detail.bind_accept_clicked(self._handle_friend_request_accept_clicked)
        self._friend_request_receiver_detail.bind_decline_clicked(self._handle_friend_request_decline_clicked)
        self._friend_request_receiver_detail.bind_block_clicked(self._handle_friend_request_block_clicked)
        self._friend_request_sender_detail.bind_open_chat_clicked(self._handle_message_clicked)
        self._friend_request_sender_detail.bind_cancel_clicked(self._handle_friend_request_cancel_clicked)
        self._friend_request_sender_detail.bind_block_clicked(self._handle_friend_request_block_clicked)
        self.blocking_service.subscribe_to_blocking_state_updates(self._handle_blocking_state_updated)
        self.contacts_service.subscribe_to_contact_list_updates(self._handle_contact_list_updated)
        self.friend_request_service.subscribe_to_pending_peer_relationship_state_updates(
            self._handle_pending_peer_relationship_state_updated,
        )

    def bind(self, main_window: MainWindow) -> None:
        self.main_window = main_window
        self.main_window.bind_contact_related_item_selected(self._handle_item_selected)
        self._show_empty_detail()
        self._refresh_contact_and_friend_request_list()

    def set_open_chat_for_contact_handler(self, handler: Callable[[str], None] | None) -> None:
        self._open_chat_for_contact_handler = handler

    def _handle_item_selected(self, item_type: ContactRelatedListItemType, value: str) -> None:
        if self.main_window is None:
            return
        if item_type in {ContactRelatedListItemType.CONTACT, ContactRelatedListItemType.BLOCKED_CONTACT}:
            self._show_contact_detail(value)
        elif item_type == ContactRelatedListItemType.FRIEND_REQUEST:
            pending_state = self.friend_request_service.get_pending_message_request_state(value)
            if pending_state is None:
                self._show_empty_detail()
                return
            if pending_state == PendingPeerRelationshipState.RECEIVED:
                self._friend_request_receiver_detail.set_decline_removes_contact(
                    self.contacts_service.is_contact(value),
                )
                self._friend_request_receiver_detail.set_username(value)
                self.main_window.set_contact_related_detail_view(self._friend_request_receiver_detail)
                return
            elif pending_state == PendingPeerRelationshipState.SENT:
                self._friend_request_sender_detail.set_username(value)
                self.main_window.set_contact_related_detail_view(self._friend_request_sender_detail)
                return

    def _handle_message_clicked(self, username: str) -> None:
        if not username:
            return
        if self._open_chat_for_contact_handler is None:
            return
        self._open_chat_for_contact_handler(username)

    def _handle_toggle_block_clicked(self, username: str) -> None:
        normalized_username = username.strip()
        if not normalized_username or self.main_window is None:
            return
        if self.blocking_service.is_blocked(normalized_username):
            self.blocking_service.unblock_username(normalized_username)
        else:
            if not self.main_window.confirm_block_contact(normalized_username):
                return
            self.friend_request_service.cancel_message_request(normalized_username)
            self.blocking_service.block_username(normalized_username)

    def _handle_friend_request_accept_clicked(self, username: str) -> None:
        normalized_username = username.strip()
        if not normalized_username:
            return
        if not self.friend_request_service.accept_message_request(normalized_username):
            return
        self._show_contact_detail(normalized_username)

    def _handle_friend_request_decline_clicked(self, username: str) -> None:
        normalized_username = username.strip()
        if not normalized_username:
            return
        if not self.friend_request_service.decline_message_request(normalized_username):
            return
        self._show_empty_detail()

    def _handle_friend_request_cancel_clicked(self, username: str) -> None:
        normalized_username = username.strip()
        if not normalized_username:
            return
        if not self.friend_request_service.cancel_message_request(normalized_username):
            return
        self._show_empty_detail()

    def _handle_friend_request_block_clicked(self, username: str) -> None:
        normalized_username = username.strip()
        if not normalized_username or self.main_window is None:
            return
        if not self.main_window.confirm_block_contact(normalized_username):
            return
        self.friend_request_service.cancel_message_request(normalized_username)
        self.blocking_service.block_username(normalized_username)
        self._show_contact_detail(normalized_username)

    def _show_contact_detail(self, username: str) -> None:
        if self.main_window is None:
            return
        if self.blocking_service.is_blocked(username):
            self._blocked_contact_detail.set_contact(username, is_blocked=True)
            self.main_window.set_contact_related_detail_view(self._blocked_contact_detail)
            return
        self._contact_detail.set_contact(username)
        self.main_window.set_contact_related_detail_view(self._contact_detail)

    def _show_empty_detail(self) -> None:
        if self.main_window is None:
            return
        self.main_window.set_contact_related_detail_view(self._empty_contact_related_detail)

    def _handle_blocking_state_updated(self, _username: str, _is_blocked: bool) -> None:
        self._refresh_contact_and_friend_request_list()

    def _handle_contact_list_updated(self) -> None:
        self._refresh_contact_and_friend_request_list()

    def _handle_pending_peer_relationship_state_updated(self, _update: PendingPeerRelationshipStateUpdate) -> None:
        self._refresh_contact_and_friend_request_list()

    def _refresh_contact_and_friend_request_list(self) -> None:
        if self.main_window is None:
            return
        pending_friend_request_usernames = set(self.friend_request_service.get_pending_friend_requests_usernames())
        contact_usernames = set(self.contacts_service.get_contact_usernames())
        blocked_contact_usernames = self.blocking_service.all_blocked_usernames()
        pending_friend_request_usernames.difference_update(blocked_contact_usernames)
        contact_usernames.difference_update(blocked_contact_usernames)
        self.main_window.set_contact_related_list(
            sorted(pending_friend_request_usernames),
            sorted(contact_usernames),
            sorted(blocked_contact_usernames),
        )
        current_selection = self.main_window.get_selected_contact_related_item()
        if current_selection is None:
            self._show_empty_detail()
            return
        item_type, value = current_selection
        self._handle_item_selected(item_type, value)
