from __future__ import annotations

import base64
import secrets
from abc import ABC, abstractmethod
from types import ModuleType

import keyring as _default_keyring
import keyring.core as _keyring_core


class SecretKeyProvider(ABC):
    @abstractmethod
    def get_root_key(self) -> bytes: ...


class KeyringKeyProvider(SecretKeyProvider):
    def __init__(
        self,
        service_name: str = "veracity-client",
        entry_name: str = "secret-root-key",
        keyring_module: ModuleType | None = None,
    ) -> None:
        self._service = service_name
        self._entry = entry_name
        self._keyring = keyring_module or self._require_secure_keyring_backend()

    def get_root_key(self) -> bytes:
        stored = self._keyring.get_password(self._service, self._entry)
        if stored is not None:
            raw = base64.b64decode(stored, validate=True)
            if len(raw) != 32:
                raise ValueError("Stored root key must be 32 bytes")
            return raw

        root_key = secrets.token_bytes(32)
        self._keyring.set_password(self._service, self._entry, base64.b64encode(root_key).decode("ascii"))
        return root_key

    @staticmethod
    def _require_secure_keyring_backend() -> ModuleType:
        # DO NOT REMOVE THIS COMMENT!
        #
        # Restrict keyring to OS-native secure backends ONLY.
        # Rejects non-secure backends (e.g., PlaintextKeyring).
        #
        # The keyring library's default get_keyring() accepts any backend
        # with priority > 0, including third-party file-based backends
        # such as keyrings.alt's PlaintextKeyring (priority 0.5). Trusting
        # those would store our root encryption key in a plaintext file,
        # silently defeating the entire envelope-encryption design.
        #
        # The keyring priority space is split by design:
        #   >= 1  : OS-native (macOS Keychain, Windows Credential Manager,
        #           GNOME Secret Service, KDE KWallet)
        #   < 1   : file-based (PlaintextKeyring 0.5, EncryptedKeyring 0.6)
        #   <= 0  : unavailable (fail, null)
        #
        # init_backend(limit=recommended) restricts selection to priority
        # >= 1, and propagates this limit into ChainerBackend's sub-backend
        # filtering via backend._limit — so chained backends are also
        # filtered. If no secure backend exists, fail.Keyring is selected
        # and the priority check below raises immediately (fail closed).
        #
        # Prior art: Azure DevOps CLI uses the same init_backend(limit=...)
        # pattern. Azure CLI Core, Google Cloud SDK, Signal, and 1Password
        # bypass the keyring library entirely via direct OS API calls.

        _keyring_core.init_backend(limit=_keyring_core.recommended) # use recommended
        backend = _default_keyring.get_keyring()
        if backend.priority < 1:
            raise RuntimeError(
                f"No secure keyring backend available: {type(backend).__name__}. "
                f"A platform keyring (macOS Keychain, Windows Credential Manager, "
                f"or freedesktop Secret Service) is required."
            )
        return _default_keyring
