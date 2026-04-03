"""
X3DH key agreement helpers for initiator and responder.
The term 'key agreement' means that two parties can derive a shared secret key from their public keys.
"""

from __future__ import annotations

from dataclasses import dataclass

from cryptography.hazmat.primitives.hashes import SHA256
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from crypto.diffle_hellman import df
from crypto.x3dh_keys import generate_x25519_keypair

_X3DH_INFO = b"VERACITY-X3DH"  # ref: https://signal.org/docs/specifications/x3dh/#x3dh-parameters
_X3DH_HKDF_SALT = b"\x00" * 32
_X3DH_F_PADDING = b"\xff" * 32


@dataclass(frozen=True)
class X3DHInitiatorResult:
    """The shared key and the ephemeral public key that must be sent to the responder."""
    shared_key: bytes
    ephemeral_pub: bytes


def derive_shared_key(*dhs: bytes) -> bytes:
    """
    SK = KDF(DH1 || DH2 || DH3 || DH4).
    ref: https://signal.org/docs/specifications/x3dh/#cryptographic-notation
    """
    dh_concat = b"".join(dhs)
    return HKDF(
        algorithm=SHA256(),
        length=32,
        salt=_X3DH_HKDF_SALT,
        info=_X3DH_INFO,
    ).derive(_X3DH_F_PADDING + dh_concat)


def x3dh_initiate(
    *,
    ik_priv_initiator: bytes,
    ik_pub_responder: bytes,
    spk_pub_responder: bytes,
    opk_pub_responder: bytes | None = None,
) -> X3DHInitiatorResult:
    """
    Initiator side of the X3DH key agreement.
    ref: https://signal.org/docs/specifications/x3dh/#sending-the-initial-message
    """
    ek_priv, ek_pub = generate_x25519_keypair()
    dh1 = df(ik_priv_initiator, spk_pub_responder)
    dh2 = df(ek_priv, ik_pub_responder)
    dh3 = df(ek_priv, spk_pub_responder)
    dhs = [dh1, dh2, dh3]
    if opk_pub_responder is not None:
        dh4 = df(ek_priv, opk_pub_responder)
        dhs.append(dh4)
    return X3DHInitiatorResult(shared_key=derive_shared_key(*dhs), ephemeral_pub=ek_pub)


def x3dh_respond(
    *,
    ik_priv_responder: bytes,
    spk_priv_responder: bytes,
    ik_pub_initiator: bytes,
    ek_pub_initiator: bytes,
    opk_priv_responder: bytes | None = None,
) -> bytes:
    """
    Responder side of the X3DH key agreement.
    ref: https://signal.org/docs/specifications/x3dh/#receiving-the-initial-message
    """
    dh1 = df(spk_priv_responder, ik_pub_initiator)
    dh2 = df(ik_priv_responder, ek_pub_initiator)
    dh3 = df(spk_priv_responder, ek_pub_initiator)
    dhs = [dh1, dh2, dh3]
    if opk_priv_responder is not None:
        dh4 = df(opk_priv_responder, ek_pub_initiator)
        dhs.append(dh4)
    return derive_shared_key(*dhs)
