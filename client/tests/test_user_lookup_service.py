import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock

CLIENT_ROOT = Path(__file__).resolve().parents[1]
if str(CLIENT_ROOT) not in sys.path:
    sys.path.insert(0, str(CLIENT_ROOT))

from network.users_api import UserExistenceAPIResult
from services.user_lookup_service import UserLookupService


class UserLookupServiceTests(unittest.TestCase):
    def test_returns_no_active_session_without_logged_in_user(self) -> None:
        service = UserLookupService(logged_in_username="", users_api=MagicMock(), token_store=MagicMock())

        result = service.lookup_existing_user("bob")

        self.assertFalse(result.is_success)
        self.assertEqual(result.message, "No active session.")

    def test_returns_no_active_session_without_access_token(self) -> None:
        users_api = MagicMock()
        token_store = MagicMock()
        token_store.get_access_token.return_value = None
        service = UserLookupService(logged_in_username="alice", users_api=users_api, token_store=token_store)

        result = service.lookup_existing_user("bob")

        self.assertFalse(result.is_success)
        self.assertEqual(result.message, "No active session.")
        users_api.request_user_existence.assert_not_called()

    def test_normalizes_username_before_lookup(self) -> None:
        users_api = MagicMock()
        token_store = MagicMock()
        token_store.get_access_token.return_value = "token"
        users_api.request_user_existence.return_value = UserExistenceAPIResult(
            True,
            "User lookup succeeded.",
            exists=True,
            username="bob",
        )
        service = UserLookupService(logged_in_username="alice", users_api=users_api, token_store=token_store)

        result = service.lookup_existing_user("  Bob  ")

        self.assertTrue(result.is_success)
        self.assertTrue(result.exists)
        users_api.request_user_existence.assert_called_once_with("token", "bob")

    def test_passes_through_lookup_failure(self) -> None:
        users_api = MagicMock()
        token_store = MagicMock()
        token_store.get_access_token.return_value = "token"
        users_api.request_user_existence.return_value = UserExistenceAPIResult(
            False,
            "Cannot connect to server.",
            username="bob",
        )
        service = UserLookupService(logged_in_username="alice", users_api=users_api, token_store=token_store)

        result = service.lookup_existing_user("bob")

        self.assertFalse(result.is_success)
        self.assertEqual(result.message, "Cannot connect to server.")
        self.assertEqual(result.username, "bob")

    def test_returns_false_exists_when_user_is_missing(self) -> None:
        users_api = MagicMock()
        token_store = MagicMock()
        token_store.get_access_token.return_value = "token"
        users_api.request_user_existence.return_value = UserExistenceAPIResult(
            True,
            "User lookup succeeded.",
            exists=False,
            username="ghost",
        )
        service = UserLookupService(logged_in_username="alice", users_api=users_api, token_store=token_store)

        result = service.lookup_existing_user("ghost")

        self.assertTrue(result.is_success)
        self.assertFalse(result.exists)
        self.assertEqual(result.username, "ghost")


if __name__ == "__main__":
    unittest.main()
