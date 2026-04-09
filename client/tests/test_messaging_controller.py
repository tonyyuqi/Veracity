import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock

CLIENT_ROOT = Path(__file__).resolve().parents[1]
if str(CLIENT_ROOT) not in sys.path:
    sys.path.insert(0, str(CLIENT_ROOT))

from controllers.messaging_controller import MessagingController
from services.friend_request_service import FriendRequestInitiationPermission
from services.messaging_service import DirectMessagePermission
from services.user_lookup_service import UserLookupResult


class MessagingControllerNewMessageTests(unittest.TestCase):
    def test_new_message_opens_chat_when_user_exists(self) -> None:
        controller, main_window, user_lookup_service = _make_controller()
        main_window.prompt_new_message_contact_username.return_value = "Bob"
        user_lookup_service.lookup_existing_user.return_value = UserLookupResult(
            True,
            "User lookup succeeded.",
            exists=True,
            username="bob",
        )
        controller.open_chat_with_contact = MagicMock()

        controller.handle_new_message_clicked()

        user_lookup_service.lookup_existing_user.assert_called_once_with("Bob")
        controller.open_chat_with_contact.assert_called_once_with("bob")
        main_window.inform_user_not_found.assert_not_called()
        main_window.inform_user_lookup_failed.assert_not_called()

    def test_new_message_does_not_open_chat_when_user_missing(self) -> None:
        controller, main_window, user_lookup_service = _make_controller()
        main_window.prompt_new_message_contact_username.return_value = "ghost"
        user_lookup_service.lookup_existing_user.return_value = UserLookupResult(
            True,
            "User lookup succeeded.",
            exists=False,
            username="ghost",
        )
        controller.open_chat_with_contact = MagicMock()

        controller.handle_new_message_clicked()

        controller.open_chat_with_contact.assert_not_called()
        main_window.inform_user_not_found.assert_called_once_with("ghost")
        main_window.inform_user_lookup_failed.assert_not_called()

    def test_new_message_does_not_open_chat_when_lookup_fails(self) -> None:
        controller, main_window, user_lookup_service = _make_controller()
        main_window.prompt_new_message_contact_username.return_value = "bob"
        user_lookup_service.lookup_existing_user.return_value = UserLookupResult(
            False,
            "Cannot connect to server.",
            username="bob",
        )
        controller.open_chat_with_contact = MagicMock()

        controller.handle_new_message_clicked()

        controller.open_chat_with_contact.assert_not_called()
        main_window.inform_user_not_found.assert_not_called()
        main_window.inform_user_lookup_failed.assert_called_once_with("Cannot connect to server.")

    def test_update_message_sending_state_enables_friend_request_but_disables_timer_for_non_contact(self) -> None:
        controller, main_window, _user_lookup_service = _make_controller()
        controller.chat_view = MagicMock()
        controller._selected_contact_username = "bob"
        controller.messaging_service.get_direct_message_permission.return_value = DirectMessagePermission(
            False,
            "Add this user as a friend before using direct messaging features.",
            requires_contact=True,
        )
        controller.friend_request_service.get_friend_request_initiation_permission.return_value = (
            FriendRequestInitiationPermission(True)
        )

        controller._update_message_sending_state()

        main_window.set_message_sending_enabled.assert_called_once_with(
            True,
            "You have not added this user as a friend. This message will be a friend request.",
        )
        controller.chat_view.set_self_destruct_timer_enabled.assert_called_once_with(
            False,
            "Add this user as a friend before using direct messaging features.",
        )


def _make_controller() -> tuple[MessagingController, MagicMock, MagicMock]:
    messaging_service = MagicMock()
    friend_request_service = MagicMock()
    recent_contact_service = MagicMock()
    contacts_service = MagicMock()
    blocking_service = MagicMock()
    message_destruction_service = MagicMock()
    user_lookup_service = MagicMock()
    controller = MessagingController(
        logged_in_username="alice",
        messaging_service=messaging_service,
        friend_request_service=friend_request_service,
        recent_contact_service=recent_contact_service,
        contacts_service=contacts_service,
        blocking_service=blocking_service,
        message_destruction_service=message_destruction_service,
        user_lookup_service=user_lookup_service,
    )
    main_window = MagicMock()
    controller.main_window = main_window
    return controller, main_window, user_lookup_service


if __name__ == "__main__":
    unittest.main()
