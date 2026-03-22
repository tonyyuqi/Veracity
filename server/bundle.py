"""
Helpers for canonical prekey-bundle encoding and signature verification.
"""

from __future__ import annotations

import base64
import binascii
from datetime import datetime, timezone

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

SIG_CONTEXT = "PV-BUNDLE-SIG"
_UTC_FORMAT = "%Y-%m-%dT%H:%M:%SZ"


def canonicalize_utc_datetime(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc).replace(microsecond=0)
    return value.astimezone(timezone.utc).replace(microsecond=0)


def format_canonical_utc(value: datetime) -> str:
    return canonicalize_utc_datetime(value).strftime(_UTC_FORMAT)


def encode_bundle_sig_msg(
    username: str,
    ik_pub_dh: str,
    spk_id: str,
    spk_pub: str,
    spk_exp: datetime,
) -> bytes:
    parts = (
        SIG_CONTEXT,
        username,
        ik_pub_dh,
        spk_id,
        spk_pub,
        format_canonical_utc(spk_exp),
    )
    return "\0".join(parts).encode("utf-8")


def verify_bundle_sig(
    ik_pub_sig: str,
    username: str,
    ik_pub_dh: str,
    spk_id: str,
    spk_pub: str,
    spk_exp: datetime,
    sig_b64: str,
) -> bool:
    try:
        public_key = Ed25519PublicKey.from_public_bytes(
            base64.b64decode(ik_pub_sig, validate=True)
        )
        signature = base64.b64decode(sig_b64, validate=True)
        message = encode_bundle_sig_msg(
            username=username,
            ik_pub_dh=ik_pub_dh,
            spk_id=spk_id,
            spk_pub=spk_pub,
            spk_exp=spk_exp,
        )
        public_key.verify(signature, message)
        return True
    except (ValueError, binascii.Error, InvalidSignature):
        return False
