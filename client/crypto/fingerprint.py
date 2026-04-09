from __future__ import annotations

from hashlib import sha256


def compute_peer_fingerprint(
    device_id: str,
    signing_public_key: bytes,
    dh_public_key: bytes,
) -> str:
    payload = b"\n".join([
        device_id.encode("utf-8"),
        signing_public_key,
        dh_public_key,
    ])
    digest = sha256(payload).hexdigest().upper()
    groups = [digest[index:index + 4] for index in range(0, len(digest), 4)]
    return " ".join(groups)
