from __future__ import annotations

import base64

from crypto.x3dh_keys import sign_session_bind
from network.auth_api import AuthAPI
from services.prekey_service import PrekeyService
from storage.ratchet_state_store import RatchetStateStore
from storage.session_key_store import SessionKeyStore


class DeviceSessionService:
    """
    Ensure the current auth session is upgraded to an active device session.

    A fresh login creates only a bearer-authenticated session. This service
    closes the gap between "logged in" and "logged in on the user's active
    device" by choosing exactly one recovery path:

    1. Re-bind an existing local device identity to the current session.
    2. Register a brand-new device identity and let the server bind it.

    If re-binding fails, local device material is discarded before a new
    device is registered. This prevents stale local crypto state from being
    reused after the server has rejected the old device identity.
    """

    def __init__(
        self,
        auth_api: AuthAPI | None = None,
        prekey_service: PrekeyService | None = None,
        session_key_store: SessionKeyStore | None = None,
        ratchet_state_store: RatchetStateStore | None = None,
    ) -> None:
        self._auth_api = auth_api or AuthAPI()
        self._prekey_service = prekey_service or PrekeyService()
        self._session_key_store = session_key_store or SessionKeyStore()
        self._ratchet_state_store = ratchet_state_store or RatchetStateStore()

    def ensure_active_device_session(self, username: str, access_token: str) -> tuple[bool, str]:
        session_result = self._auth_api.request_session_from_server(access_token)
        if not session_result.is_success:
            return False, session_result.message

        session_data = session_result.data or {}
        session_id = session_data.get("session_id")
        bound_device_id = session_data.get("device_id")
        if not isinstance(session_id, str) or not session_id:
            return False, "Session validation failed: session_id missing in response."

        if isinstance(bound_device_id, str) and bound_device_id:
            return True, "Active device session is ready."

        local_registration = self._prekey_service.get_local_device_registration(username)
        if local_registration is not None:
            bind_result = self._auth_api.request_bind_session_device(
                access_token=access_token,
                device_id=local_registration.device_id,
                bind_signature=self._make_bind_signature(
                    signing_private_key=local_registration.signing_priv,
                    session_id=session_id,
                    username=username,
                    device_id=local_registration.device_id,
                ),
            )
            if bind_result.is_success:
                return True, "Active device session restored."
            self._reset_local_device_state(username)

        register_result = self._prekey_service.register_device(username, access_token)
        if register_result.is_success:
            return True, "Active device session established."
        return False, f"Failed to establish active device session: {register_result.message}"

    def _reset_local_device_state(self, username: str) -> None:
        self._prekey_service.clear_local_device_registration(username)
        self._session_key_store.clear_all_for_user(username)
        self._ratchet_state_store.clear_all_for_user(username)

    @staticmethod
    def _make_bind_signature(
        *,
        signing_private_key: bytes,
        session_id: str,
        username: str,
        device_id: str,
    ) -> str:
        raw_signature = sign_session_bind(
            signing_private_key=signing_private_key,
            session_id=session_id,
            username=username,
            device_id=device_id,
        )
        return _b64(raw_signature)


def _b64(raw: bytes) -> str:
    return base64.b64encode(raw).decode("ascii")
