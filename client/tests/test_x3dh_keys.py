import os
import sys
import unittest
from datetime import datetime, timedelta, timezone

CLIENT_ROOT = __import__("pathlib").Path(__file__).resolve().parents[1]
if str(CLIENT_ROOT) not in sys.path:
    sys.path.insert(0, str(CLIENT_ROOT))

from crypto.x3dh_keys import (
    generate_ed25519_keypair,
    generate_x25519_keypair,
    sign_session_bind,
    sign_prekey_bundle,
    verify_prekey_bundle,
    _encode_bundle_message,
    _encode_session_bind_message,
)

# ---------------------------------------------------------------------------
# Frozen test vector — computed once via server/bundle.py, hardcoded here.
# Ed25519 is deterministic (RFC 8032): same key + same message = same sig.
# ---------------------------------------------------------------------------
_TV_SIGNING_PRIV = bytes.fromhex("01f7dd64070a4c9154e8c40ef1dda1afab9306b5fac1c71decba55621bf8581e")
_TV_SIGNING_PUB = bytes.fromhex("8c54208330443af5360e2bc8412138d78127301bd3edb25a380aaffd6b474f05")
_TV_DH_PUB = bytes.fromhex("19d12b67022fb512e28d7fcff59595e9e85867bde2976b83d781ce5f0a004e36")
_TV_SPK_PUB = bytes.fromhex("e5cb6353cdfc527375a9d9e0d06959592871e6d4973729d1daced2c4f7162937")
_TV_USERNAME = "alice"
_TV_SPK_ID = "550e8400-e29b-41d4-a716-446655440000"
_TV_EXPIRES = datetime(2030, 1, 1, tzinfo=timezone.utc)
_TV_EXPECTED_MESSAGE = (
    b"PV-BUNDLE-SIG\x00alice\x00"
    b"GdErZwIvtRLijX/P9ZWV6ehYZ73il2uD14HOXwoATjY=\x00"
    b"550e8400-e29b-41d4-a716-446655440000\x00"
    b"5ctjU838UnN1qdng0GlZWShx5tSXNynR2s7SxPcWKTc=\x00"
    b"2030-01-01T00:00:00Z"
)
_TV_EXPECTED_SIGNATURE = bytes.fromhex(
    "e0c2b148701e936d64cc39a19bc8bc9db261aee5a4e172ec2970401d17af15a4"
    "8765b5dcfcbeff65e2657269852936329b8877c176e2352daa09f4b08d04d80d"
)
_TV_SESSION_ID = "1c60f0c6-88b6-4f2a-b3b5-3d72dce7fe98"
_TV_DEVICE_ID = "2f0a9b61-38f7-4481-a7cc-4e39a2f50a53"
_TV_EXPECTED_BIND_MESSAGE = (
    b"PV-SESSION-BIND\x00"
    b"1c60f0c6-88b6-4f2a-b3b5-3d72dce7fe98\x00"
    b"alice\x00"
    b"2f0a9b61-38f7-4481-a7cc-4e39a2f50a53"
)
_TV_EXPECTED_BIND_SIGNATURE = bytes.fromhex(
    "2278e1aa3f752c5dccaf56bd2d4f10351c14a0897ef01d8330f373d17dd850e5"
    "148e673970f866d06465a57f5fce144a4b834792c2e887169ef8cc6749f4e10b"
)


def _sign(priv, username, dh_pub, spk_id, spk_pub, expires_at):
    return sign_prekey_bundle(
        signing_private_key=priv, username=username, identity_dh_pub=dh_pub,
        signed_prekey_id=spk_id, signed_prekey_pub=spk_pub, expires_at=expires_at,
    )


def _verify(pub, sig, username, dh_pub, spk_id, spk_pub, expires_at):
    return verify_prekey_bundle(
        signing_public_key=pub, signature=sig, username=username,
        identity_dh_pub=dh_pub, signed_prekey_id=spk_id,
        signed_prekey_pub=spk_pub, expires_at=expires_at,
    )


class KeyGenerationTests(unittest.TestCase):
    def test_ed25519_keypair_lengths(self) -> None:
        priv, pub = generate_ed25519_keypair()
        self.assertEqual(len(priv), 32)
        self.assertEqual(len(pub), 32)

    def test_x25519_keypair_lengths(self) -> None:
        priv, pub = generate_x25519_keypair()
        self.assertEqual(len(priv), 32)
        self.assertEqual(len(pub), 32)

    def test_ed25519_keypairs_are_unique(self) -> None:
        _, pub_a = generate_ed25519_keypair()
        _, pub_b = generate_ed25519_keypair()
        self.assertNotEqual(pub_a, pub_b)

    def test_x25519_keypairs_are_unique(self) -> None:
        _, pub_a = generate_x25519_keypair()
        _, pub_b = generate_x25519_keypair()
        self.assertNotEqual(pub_a, pub_b)

    def test_ed25519_reconstruction_round_trip(self) -> None:
        priv, pub = generate_ed25519_keypair()
        sig = _sign(priv, _TV_USERNAME, _TV_DH_PUB, _TV_SPK_ID, _TV_SPK_PUB, _TV_EXPIRES)
        self.assertTrue(_verify(pub, sig, _TV_USERNAME, _TV_DH_PUB, _TV_SPK_ID, _TV_SPK_PUB, _TV_EXPIRES))


class SignVerifyTests(unittest.TestCase):
    def test_sign_verify_round_trip(self) -> None:
        priv, pub = generate_ed25519_keypair()
        dh_pub = os.urandom(32)
        spk_pub = os.urandom(32)
        exp = datetime.now(timezone.utc) + timedelta(days=30)

        sig = _sign(priv, "bob", dh_pub, _TV_SPK_ID, spk_pub, exp)
        self.assertTrue(_verify(pub, sig, "bob", dh_pub, _TV_SPK_ID, spk_pub, exp))

    def test_wrong_key_rejects(self) -> None:
        priv_a, _ = generate_ed25519_keypair()
        _, pub_b = generate_ed25519_keypair()

        sig = _sign(priv_a, _TV_USERNAME, _TV_DH_PUB, _TV_SPK_ID, _TV_SPK_PUB, _TV_EXPIRES)
        self.assertFalse(_verify(pub_b, sig, _TV_USERNAME, _TV_DH_PUB, _TV_SPK_ID, _TV_SPK_PUB, _TV_EXPIRES))

    def test_tampered_signature_rejects(self) -> None:
        sig = bytearray(_TV_EXPECTED_SIGNATURE)
        sig[0] ^= 0xFF
        self.assertFalse(_verify(
            _TV_SIGNING_PUB, bytes(sig),
            _TV_USERNAME, _TV_DH_PUB, _TV_SPK_ID, _TV_SPK_PUB, _TV_EXPIRES,
        ))

    def test_tampered_username_rejects(self) -> None:
        self.assertFalse(_verify(
            _TV_SIGNING_PUB, _TV_EXPECTED_SIGNATURE,
            "mallory", _TV_DH_PUB, _TV_SPK_ID, _TV_SPK_PUB, _TV_EXPIRES,
        ))

    def test_malformed_public_key_returns_false(self) -> None:
        self.assertFalse(_verify(
            b"\x00" * 16, _TV_EXPECTED_SIGNATURE,
            _TV_USERNAME, _TV_DH_PUB, _TV_SPK_ID, _TV_SPK_PUB, _TV_EXPIRES,
        ))


class DatetimeHandlingTests(unittest.TestCase):
    def test_naive_datetime_rejected(self) -> None:
        priv, _ = generate_ed25519_keypair()
        naive = datetime(2030, 1, 1)
        with self.assertRaises(ValueError):
            _sign(priv, "alice", _TV_DH_PUB, _TV_SPK_ID, _TV_SPK_PUB, naive)

    def test_timezone_canonicalization(self) -> None:
        priv, pub = generate_ed25519_keypair()
        utc_time = datetime(2030, 6, 15, 4, 0, 0, tzinfo=timezone.utc)
        plus8_time = datetime(2030, 6, 15, 12, 0, 0, tzinfo=timezone(timedelta(hours=8)))

        sig = _sign(priv, "alice", _TV_DH_PUB, _TV_SPK_ID, _TV_SPK_PUB, utc_time)
        self.assertTrue(_verify(pub, sig, "alice", _TV_DH_PUB, _TV_SPK_ID, _TV_SPK_PUB, plus8_time))


class CrossServerInteropTests(unittest.TestCase):
    """Verify byte-identical compatibility with server/bundle.py."""

    def test_message_encoding_matches_server(self) -> None:
        message = _encode_bundle_message(
            _TV_USERNAME, _TV_DH_PUB, _TV_SPK_ID, _TV_SPK_PUB, _TV_EXPIRES,
        )
        self.assertEqual(message, _TV_EXPECTED_MESSAGE)

    def test_signature_matches_server(self) -> None:
        sig = _sign(_TV_SIGNING_PRIV, _TV_USERNAME, _TV_DH_PUB, _TV_SPK_ID, _TV_SPK_PUB, _TV_EXPIRES)
        self.assertEqual(sig, _TV_EXPECTED_SIGNATURE)

    def test_server_signature_verifies(self) -> None:
        self.assertTrue(_verify(
            _TV_SIGNING_PUB, _TV_EXPECTED_SIGNATURE,
            _TV_USERNAME, _TV_DH_PUB, _TV_SPK_ID, _TV_SPK_PUB, _TV_EXPIRES,
        ))

    def test_session_bind_message_encoding_matches_server(self) -> None:
        message = _encode_session_bind_message(_TV_SESSION_ID, _TV_USERNAME, _TV_DEVICE_ID)
        self.assertEqual(message, _TV_EXPECTED_BIND_MESSAGE)

    def test_session_bind_signature_matches_server(self) -> None:
        signature = sign_session_bind(
            signing_private_key=_TV_SIGNING_PRIV,
            session_id=_TV_SESSION_ID,
            username=_TV_USERNAME,
            device_id=_TV_DEVICE_ID,
        )
        self.assertEqual(signature, _TV_EXPECTED_BIND_SIGNATURE)


if __name__ == "__main__":
    unittest.main()
