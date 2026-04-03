"""
X3DH shared-key demo.

1. Registers two users (Alice & Bob)
2. Registers devices for both
3. Performs the X3DH key agreement so both sides derive the same shared secret.

Prerequisites:
  1. Server is running:  cd server && uv run python main.py
  2. Run this script:    cd client && uv run python demo/x3dh_demo.py

Server address is http://127.0.0.1:8000 by default.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import struct
import sys
import time
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from crypto.x3dh_key_agreement import x3dh_initiate, x3dh_respond
from crypto.x3dh_keys import (
    generate_ed25519_keypair,
    generate_x25519_keypair,
    sign_prekey_bundle,
)
from network.auth_api import AuthAPI
from network.devices_api import DevicesAPI


SERVER_ADDR = "http://127.0.0.1:8000"


def _totp(secret_b32: str, digits: int = 6, period: int = 30) -> str:
    """Generate a TOTP code from a base32-encoded secret."""
    key = base64.b32decode(secret_b32.upper())
    counter = struct.pack(">Q", int(time.time()) // period)
    mac = hmac.new(key, counter, hashlib.sha1).digest()
    offset = mac[-1] & 0x0F
    code = struct.unpack(">I", mac[offset : offset + 4])[0] & 0x7FFFFFFF
    return str(code % (10**digits)).zfill(digits)


def _extract_secret_from_otp_uri(uri: str) -> str:
    """Pull the base32 secret out of an otpauth:// URI."""
    from urllib.parse import parse_qs, urlparse

    parsed = urlparse(uri)
    params = parse_qs(parsed.query)
    return params["secret"][0]


def register_device(devices_api: DevicesAPI, username: str, token: str) -> dict:
    sign_priv, sign_pub = generate_ed25519_keypair()
    ik_dh_priv, ik_dh_pub = generate_x25519_keypair()
    spk_id = str(uuid4())
    spk_priv, spk_pub = generate_x25519_keypair()
    spk_exp = datetime.now(timezone.utc) + timedelta(days=30)

    opks = []
    opk_pairs = []
    for _ in range(5):  # Generate 5 one-time prekeys for each device
        opk_id = str(uuid4())
        opk_priv, opk_pub = generate_x25519_keypair()
        opks.append((opk_id, opk_pub))
        opk_pairs.append((opk_id, opk_priv, opk_pub))

    bundle_signature = sign_prekey_bundle(
        signing_private_key=sign_priv,
        username=username,
        identity_dh_pub=ik_dh_pub,
        signed_prekey_id=spk_id,
        signed_prekey_pub=spk_pub,
        expires_at=spk_exp,
    )

    register_result = devices_api.register_prekey_bundle(
        access_token=token,
        identity_signing_pub=sign_pub,
        identity_dh_pub=ik_dh_pub,
        signed_prekey_id=spk_id,
        signed_prekey_pub=spk_pub,
        signed_prekey_expires_at=spk_exp,
        bundle_signature=bundle_signature,
        one_time_prekeys=opks,
    )
    if not register_result.is_success or register_result.device_id is None:
        print(f"    FAILED: {register_result.message}")
        sys.exit(1)

    return {
        "device_id": register_result.device_id,
        "sign_priv": sign_priv, "sign_pub": sign_pub,
        "ik_dh_priv": ik_dh_priv, "ik_dh_pub": ik_dh_pub,
        "spk_id": spk_id, "spk_priv": spk_priv, "spk_pub": spk_pub,
        "spk_exp": spk_exp,
        "opk_pairs": opk_pairs,
    }


def main() -> None:
    PASSWORD = "DemoPass1!"
    auth_api = AuthAPI(base_url=SERVER_ADDR)
    devices_api = DevicesAPI(base_url=SERVER_ADDR)

    # MARK: 1. Register Alice & Bob

    print("Registering alice …")
    alice_reg_result = auth_api.request_register_from_server("alice", PASSWORD)
    if alice_reg_result.is_success and alice_reg_result.data is not None:
        alice_reg = alice_reg_result.data
    elif alice_reg_result.message == "Username already taken.":
        print("    alice already exists, skipping registration")
        alice_reg = None
    else:
        print(f"    FAILED: {alice_reg_result.message}")
        sys.exit(1)

    print("Registering bob …")
    bob_reg_result = auth_api.request_register_from_server("bob", PASSWORD)
    if bob_reg_result.is_success and bob_reg_result.data is not None:
        bob_reg = bob_reg_result.data
    elif bob_reg_result.message == "Username already taken.":
        print("    bob already exists, skipping registration")
        bob_reg = None
    else:
        print(f"    FAILED: {bob_reg_result.message}")
        sys.exit(1)

    if alice_reg is None or bob_reg is None:
        print("One or both users already exist. Delete server/veracity.db and restart the server, then try again.")
        sys.exit(1)

    alice_otp_secret = _extract_secret_from_otp_uri(alice_reg["otp_uri"])
    bob_otp_secret = _extract_secret_from_otp_uri(bob_reg["otp_uri"])
    print(f"    alice user_id = {alice_reg['user_id']}")
    print(f"    bob   user_id = {bob_reg['user_id']}")

    # MARK: 2. Login both
    print("Logging in alice …")
    alice_login_result = auth_api.request_login_from_server("alice", PASSWORD, _totp(alice_otp_secret))
    if not alice_login_result.is_success or alice_login_result.data is None:
        print(f"    FAILED: {alice_login_result.message}")
        sys.exit(1)
    alice_token = alice_login_result.data["access_token"]
    print(f"    alice token = {alice_token[:16]}…")

    print("Logging in bob …")
    bob_login_result = auth_api.request_login_from_server("bob", PASSWORD, _totp(bob_otp_secret))
    if not bob_login_result.is_success or bob_login_result.data is None:
        print(f"    FAILED: {bob_login_result.message}")
        sys.exit(1)
    bob_token = bob_login_result.data["access_token"]
    print(f"    bob   token = {bob_token[:16]}…")

    # MARK: 3. Register devices (prekey bundles)
    print("Registering Alice's device …")
    alice_dev = register_device(devices_api, "alice", alice_token)
    print(f"    device_id = {alice_dev['device_id']}")

    print("Registering Bob's device …")
    bob_dev = register_device(devices_api, "bob", bob_token)
    print(f"    device_id = {bob_dev['device_id']}")

    # MARK: 4. Bob claims Alice's prekey bundle
    print("Bob claims Alice's prekey bundle from server …")
    claim_result = devices_api.claim_prekey_bundle(access_token=bob_token, target_username="alice")
    if not claim_result.is_success or claim_result.bundle is None:
        print(f"    FAILED: {claim_result.message}")
        sys.exit(1)
    claimed = claim_result.bundle
    print(f"    got device_id       = {claimed.device_id}")
    print(f"    got signed_prekey   = {claimed.signed_prekey_id[:8]}…")
    opk = claimed.one_time_prekey_pub
    print(f"    got one_time_prekey = {'YES' if opk else 'NONE'}")

    # MARK: 5. Bob (initiator) computes shared key
    print("Bob (initiator) performs X3DH …")
    bob_result = x3dh_initiate(
        ik_priv_initiator=bob_dev["ik_dh_priv"],
        ik_pub_responder=claimed.identity_dh_key,
        spk_pub_responder=claimed.signed_prekey_pub,
        opk_pub_responder=opk,
    )
    bob_side_shared_key = bob_result.shared_key
    print(f"    Bob's  SK = {bob_side_shared_key.hex()}")

    # MARK: 6. Alice (responder) computes shared key
    print("Alice (responder) performs X3DH …")
    alice_opk_priv = None
    if claimed.one_time_prekey_id:
        for oid, opriv, _opub in alice_dev["opk_pairs"]:
            if oid == claimed.one_time_prekey_id:
                alice_opk_priv = opriv
                break

    # NOTE: In real X3DH, Bob sends his ephemeral public key in the initial message.
    # NOTE: This demo passes it directly as a local variable.
    alice_side_shared_key = x3dh_respond(
        ik_priv_responder=alice_dev["ik_dh_priv"],
        spk_priv_responder=alice_dev["spk_priv"],
        ik_pub_initiator=bob_dev["ik_dh_pub"],
        ek_pub_initiator=bob_result.ephemeral_pub,
        opk_priv_responder=alice_opk_priv,
    )
    print(f"    Alice's SK = {alice_side_shared_key.hex()}")

    # MARK: 7. Verify
    if alice_side_shared_key == bob_side_shared_key:
        print(f"SUCCESS: Both shared keys match! Shared Key = {alice_side_shared_key.hex()}")
    else:
        print("FAILURE: Shared keys DO NOT match!")
        sys.exit(1)

    # MARK: 8. Encrypted messaging demo using the shared key
    from crypto.message_cipher import MessageCipher

    conversation_id = f"{alice_dev['device_id']}:{bob_dev['device_id']}"
    alice_cipher = MessageCipher(alice_side_shared_key, conversation_id=conversation_id)
    bob_cipher = MessageCipher(bob_side_shared_key, conversation_id=conversation_id)

    print()

    # MARK: 9. Encrypted messaging demo
    print("Encrypted Messaging Demo")

    bob_message = "Hey Alice, are you free tonight?"
    sealed = bob_cipher.encrypt(bob_message)
    print(f"  Bob   encrypts : {bob_message!r}")
    print(f"  Ciphertext     : {sealed[:48]}…")
    decrypted = alice_cipher.decrypt(sealed)
    print(f"  Alice decrypts : {decrypted!r}")
    assert decrypted == bob_message

    alice_reply = "Sure! Let's meet at 7pm."
    sealed_reply = alice_cipher.encrypt(alice_reply)
    print(f"  Alice encrypts : {alice_reply!r}")
    print(f"  Ciphertext     : {sealed_reply[:48]}…")
    decrypted_reply = bob_cipher.decrypt(sealed_reply)
    print(f"  Bob   decrypts : {decrypted_reply!r}")
    assert decrypted_reply == alice_reply

    print("\nSUCCESS: End-to-end encrypted messaging works!")


if __name__ == "__main__":
    main()
