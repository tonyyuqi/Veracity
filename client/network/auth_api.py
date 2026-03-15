class AuthAPI:
    def __init__(self) -> None:
        pass

    def request_login_credential_from_server(self, username: str, password: str) -> bool:
        # TODO: real server-side credential verification
        mock_user_store = {
            "alice": "alice123",
            "bob": "bob123",
            "admin": "admin123",
        }
        stored_password = mock_user_store.get(username)
        return stored_password == password
