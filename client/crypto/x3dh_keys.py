"""
X3DH key generation plus device-session signature helpers.

Provides Ed25519/X25519 keypair generation and Ed25519 signatures for:
- prekey bundles (`PV-BUNDLE-SIG`)
- session-to-device binding (`PV-SESSION-BIND`)

All public functions accept and return raw bytes (32-byte keys, 64-byte
signatures). Protocol-level encoding (base64 in the signed message) is
handled internally and never exposed to callers.
"""

from __future__ import annotations

import base64
from datetime import datetime, timezone

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey

_SIG_CONTEXT = "PV-BUNDLE-SIG"
_SESSION_BIND_CONTEXT = "PV-SESSION-BIND"
_UTC_FORMAT = "%Y-%m-%dT%H:%M:%SZ"


def generate_ed25519_keypair() -> tuple[bytes, bytes]:
    """Generate an Ed25519 signing keypair.

    Returns (
        private_key_32_bytes, 
        public_key_32_bytes
    ).

    The private key is the 32-byte seed; reconstruct via
    Ed25519PrivateKey.from_private_bytes(seed).
    """
    private_key = Ed25519PrivateKey.generate()
    return private_key.private_bytes_raw(), private_key.public_key().public_bytes_raw()


def generate_x25519_keypair() -> tuple[bytes, bytes]:
    """
    Generate an X25519 Diffie-Hellman keypair.

    Returns (
        private_key_32_bytes, 
        public_key_32_bytes
    )
    """
    private_key = X25519PrivateKey.generate()
    return private_key.private_bytes_raw(), private_key.public_key().public_bytes_raw()


def sign_prekey_bundle(
    *, # prevent misuse
    signing_private_key: bytes,
    username: str,
    identity_dh_pub: bytes,
    signed_prekey_id: str,
    signed_prekey_pub: bytes,
    expires_at: datetime,
) -> bytes:
    """Create an Ed25519 signature over a prekey bundle.

    All key arguments are raw bytes (32 bytes). Returns 64-byte raw signature.
    """
    message = _encode_bundle_message(
        username, identity_dh_pub, signed_prekey_id, signed_prekey_pub, expires_at,
    )
    private_key = Ed25519PrivateKey.from_private_bytes(signing_private_key)
    return private_key.sign(message)


def verify_prekey_bundle(
    *, # prevent misuse
    signing_public_key: bytes,
    signature: bytes,
    username: str,
    identity_dh_pub: bytes,
    signed_prekey_id: str,
    signed_prekey_pub: bytes,
    expires_at: datetime,
) -> bool:
    """
    Verify an Ed25519 bundle signature. 
    Returns:
        - True if valid signature.
        - False if otherwise.
    """
    message = _encode_bundle_message(
        username, identity_dh_pub, signed_prekey_id, signed_prekey_pub, expires_at,
    )
    try:
        public_key = Ed25519PublicKey.from_public_bytes(signing_public_key)
        public_key.verify(signature, message)
        return True
    except (ValueError, InvalidSignature):
        return False


def sign_session_bind(
    *,
    signing_private_key: bytes,
    session_id: str,
    username: str,
    device_id: str,
) -> bytes:
    """Create an Ed25519 signature authorizing a session-to-device bind."""
    message = _encode_session_bind_message(session_id, username, device_id)
    private_key = Ed25519PrivateKey.from_private_bytes(signing_private_key)
    return private_key.sign(message)


def _encode_bundle_message(
    username: str,
    identity_dh_pub: bytes,
    signed_prekey_id: str,
    signed_prekey_pub: bytes,
    expires_at: datetime,
) -> bytes:
    """Construct the canonical message bytes for bundle signature.

    Must produce byte-identical output to server/bundle.py:encode_bundle_sig_msg.
    Public keys are base64-encoded internally to match the server's protocol format.
    """
    if expires_at.tzinfo is None:
        raise ValueError("expires_at must be timezone-aware")
    exp_utc = expires_at.astimezone(timezone.utc).replace(microsecond=0)
    parts = (
        _SIG_CONTEXT,
        username,
        base64.b64encode(identity_dh_pub).decode("ascii"),
        signed_prekey_id,
        base64.b64encode(signed_prekey_pub).decode("ascii"),
        exp_utc.strftime(_UTC_FORMAT),
    )
    return "\0".join(parts).encode("utf-8")


def _encode_session_bind_message(
    session_id: str,
    username: str,
    device_id: str,
) -> bytes:
    parts = (
        _SESSION_BIND_CONTEXT,
        session_id,
        username,
        device_id,
    )
    return "\0".join(parts).encode("utf-8")
