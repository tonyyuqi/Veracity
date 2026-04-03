from cryptography.hazmat.primitives.asymmetric.x25519 import (
    X25519PrivateKey,
    X25519PublicKey,
)


def df(private_bytes: bytes, public_bytes: bytes) -> bytes:
    """Compute an X25519 Diffie-Hellman shared secret from raw key bytes."""
    private_key = X25519PrivateKey.from_private_bytes(private_bytes)
    public_key = X25519PublicKey.from_public_bytes(public_bytes)
    return private_key.exchange(public_key)
