"""
Double Ratchet Algorithm (Signal Protocol, Spec Section 3).
This module is intentionally designed to be as self-contained as possible.

Architecture
────────────
    DoubleRatchetCipher          <- high-level API (encrypt/decrypt strings)
        │
        ├── ratchet_encrypt()    <- pure function: state in -> (new state, header, ct) out
        ├── ratchet_decrypt()    <- pure function: state in -> (new state, pt) out (rollback on fail)
        │
        ├── kdf_rk()             <- root chain KDF   (HKDF-SHA256)
        ├── kdf_ck()             <- symmetric chain KDF (HMAC-SHA256)
        │
        ├── pad() / unpad()      <- ISO 7816-4, 80-byte blocks (Signal's production value)
        └── encrypt_message()    <- AES-256-GCM-SIV with HKDF-derived (key, nonce)

X3DH bridge:
    ratchet_init_alice(SK, bob_spk_pub) -> RatchetState   (initiator)
    ratchet_init_bob(SK, spk_priv, spk_pub) -> RatchetState   (responder)

Spec references:
    §3.1  External functions     -> kdf_rk, kdf_ck, encrypt/decrypt_message
    §3.2  State variables        -> RatchetState dataclass
    §3.3  Initialization         -> ratchet_init_alice, ratchet_init_bob
    §3.4  Encrypting messages    -> ratchet_encrypt
    §3.5  Decrypting messages    -> ratchet_decrypt
    §7.1  Integration with X3DH  -> init functions consume SK + SPK
    §7.2  Recommended algorithms -> X25519, HKDF-SHA256, HMAC-SHA256, AES-GCM-SIV
"""

from __future__ import annotations

import base64
import copy
import struct
import time
from dataclasses import dataclass, field

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes, hmac
from cryptography.hazmat.primitives.ciphers.aead import AESGCMSIV
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from crypto.diffle_hellman import df
from crypto.x3dh_keys import generate_x25519_keypair

# ┌──────────────────────────────────────────────────────────────────┐
# │ Constants                                                        │
# └──────────────────────────────────────────────────────────────────┘

MAX_SKIP = 1000
"""Max message keys that can be skipped in a single chain advance.
Prevents DoS from an attacker sending a message with a huge sequence number."""

MAX_RECEIVER_CHAINS = 5
"""Max distinct remote DH public keys whose skipped keys we retain.
When a new DH ratchet step would exceed this, the oldest chain's keys are
evicted entirely.  This mirrors Signal's approach (libsignal MAX_RECEIVER_CHAINS=5)
and bounds total storage by construction: 5 chains x 1000 keys = 5000 max."""

SKIPPED_KEY_TTL_SECONDS = 7 * 24 * 3600  # 7 days

PAD_BLOCK_SIZE = 80
"""ISO 7816-4 padding block size.  Signal-Android uses 80 bytes
(PushTransportDetails.PADDING_BLOCK_SIZE in libsignal-service)."""

_DR_RK_INFO = b"VERACITY-DR-RK"
_DR_MSG_INFO = b"VERACITY-DR-MSG"
_DR_CK_CONST_MK = b"\x01"
_DR_CK_CONST_CK = b"\x02"
_SEALED_PREFIX = "dr:"
_HEADER_SIZE = 32 + 4 + 4  # dh_pub(32) + pn(4) + n(4) = 40 bytes


# ┌──────────────────────────────────────────────────────────────────┐
# │ Exceptions                                                       │
# └──────────────────────────────────────────────────────────────────┘

class RatchetEncryptError(Exception):
    """Encryption failed (e.g. missing sending chain key)."""


class RatchetDecryptError(Exception):
    """Decryption failed (AEAD auth, corrupt state, exceeded skip limit)."""


# ┌──────────────────────────────────────────────────────────────────┐
# │ Data structures  (Spec §3.2)                                     │
# └──────────────────────────────────────────────────────────────────┘

@dataclass
class RatchetHeader:
    """Transmitted with every message.  Authenticated (via AD) but not encrypted."""
    dh_pub: bytes   # 32 bytes — sender's current ratchet public key
    pn: int         # number of messages in the sender's *previous* sending chain
    n: int          # message number in the sender's *current* sending chain


@dataclass
class RatchetState:
    """Per-peer ratchet session state.  Persisted after every encrypt/decrypt."""
    dhs_priv: bytes           # our ratchet private key  (32 bytes)
    dhs_pub: bytes            # our ratchet public key   (32 bytes)
    dhr: bytes | None         # remote ratchet public key (32 bytes or None)
    root_key: bytes           # 32 bytes
    ck_send: bytes | None     # sending chain key  (32 bytes or None)
    ck_recv: bytes | None     # receiving chain key (32 bytes or None)
    n_send: int               # sending message counter
    n_recv: int               # receiving message counter
    pn: int                   # previous sending chain length
    skipped: dict[tuple[bytes, int], tuple[bytes, float]] = field(default_factory=dict)
    # key:   (remote_dh_pub, message_number)
    # value: (message_key, stored_at_unix_timestamp)


# ┌──────────────────────────────────────────────────────────────────┐
# │ KDF functions  (Spec §3.1 + §7.2)                                │
# └──────────────────────────────────────────────────────────────────┘

def _kdf_rk(rk: bytes, dh_out: bytes) -> tuple[bytes, bytes]:
    """Root chain KDF.  Returns (new_root_key, chain_key).
    HKDF-SHA256: salt=rk, ikm=dh_out, info=_DR_RK_INFO, length=64."""
    okm = HKDF(
        algorithm=hashes.SHA256(), length=64,
        salt=rk, info=_DR_RK_INFO,
    ).derive(dh_out)
    return okm[:32], okm[32:]


def _kdf_ck(ck: bytes) -> tuple[bytes, bytes]:
    """Symmetric chain KDF.  Returns (new_chain_key, message_key).
    new_ck  = HMAC-SHA256(ck, 0x02)
    msg_key = HMAC-SHA256(ck, 0x01)"""
    def _hmac(key: bytes, data: bytes) -> bytes:
        h = hmac.HMAC(key, hashes.SHA256())
        h.update(data)
        return h.finalize()
    return _hmac(ck, _DR_CK_CONST_CK), _hmac(ck, _DR_CK_CONST_MK)


def _derive_message_enc_keys(mk: bytes) -> tuple[bytes, bytes]:
    """Expand a 32-byte message key into (enc_key_32, nonce_12).
    HKDF-SHA256: salt=zeros, ikm=mk, info=_DR_MSG_INFO, length=44.
    Deterministic nonce is safe because each mk is used exactly once;
    AES-256-GCM-SIV provides additional nonce-misuse resistance."""
    okm = HKDF(
        algorithm=hashes.SHA256(), length=44,
        salt=b"\x00" * 32, info=_DR_MSG_INFO,
    ).derive(mk)
    return okm[:32], okm[32:]


# ┌──────────────────────────────────────────────────────────────────┐
# │ Padding  (ISO 7816-4, 80-byte blocks)                            │
# └──────────────────────────────────────────────────────────────────┘

def _pad(data: bytes) -> bytes:
    """Append 0x80 boundary marker, then 0x00 bytes to the next PAD_BLOCK_SIZE multiple."""
    padded_len = _padded_length(len(data) + 1)  # +1 for 0x80
    return data + b"\x80" + b"\x00" * (padded_len - len(data) - 1)


def _unpad(data: bytes) -> bytes:
    """Strip ISO 7816-4 padding.  Raises RatchetDecryptError on malformed input."""
    for i in range(len(data) - 1, -1, -1):
        if data[i] == 0x80:
            return data[:i]
        if data[i] != 0x00:
            raise RatchetDecryptError("Malformed padding: unexpected non-zero byte")
    raise RatchetDecryptError("Malformed padding: no 0x80 boundary marker found")


def _padded_length(length: int) -> int:
    return ((length + PAD_BLOCK_SIZE - 1) // PAD_BLOCK_SIZE) * PAD_BLOCK_SIZE


# ┌──────────────────────────────────────────────────────────────────┐
# │ AEAD  (AES-256-GCM-SIV)                                          │
# └──────────────────────────────────────────────────────────────────┘

def _encrypt_message(mk: bytes, plaintext_padded: bytes, ad: bytes) -> bytes:
    enc_key, nonce = _derive_message_enc_keys(mk)
    return AESGCMSIV(enc_key).encrypt(nonce, plaintext_padded, ad)


def _decrypt_message(mk: bytes, ciphertext: bytes, ad: bytes) -> bytes:
    enc_key, nonce = _derive_message_enc_keys(mk)
    try:
        return AESGCMSIV(enc_key).decrypt(nonce, ciphertext, ad)
    except InvalidTag as exc:
        raise RatchetDecryptError("AEAD authentication failed") from exc


# ┌──────────────────────────────────────────────────────────────────┐
# │ Header encoding                                                  │
# └──────────────────────────────────────────────────────────────────┘

def _encode_header(header: RatchetHeader) -> bytes:
    """dh_pub(32) || pn(4 big-endian) || n(4 big-endian) = 40 bytes."""
    return header.dh_pub + struct.pack(">II", header.pn, header.n)


def _decode_header(data: bytes) -> RatchetHeader:
    if len(data) < _HEADER_SIZE:
        raise RatchetDecryptError("Header too short")
    dh_pub = data[:32]
    pn, n = struct.unpack(">II", data[32:40])
    return RatchetHeader(dh_pub=dh_pub, pn=pn, n=n)


# ┌──────────────────────────────────────────────────────────────────┐
# │ AD construction  (X3DH spec: AD = IK_A || IK_B)                  │
# └──────────────────────────────────────────────────────────────────┘

def _build_ad(ik_initiator: bytes, ik_responder: bytes, header: RatchetHeader) -> bytes:
    """CONCAT(AD, header) per Spec §3.4.
    AD = IK_initiator_pub(32) || IK_responder_pub(32).
    Result = AD(64) || header_bytes(40) = 104 bytes."""
    return ik_initiator + ik_responder + _encode_header(header)


# ┌──────────────────────────────────────────────────────────────────┐
# │ Initialization  (Spec §3.3 + §7.1)                               │
# └──────────────────────────────────────────────────────────────────┘

def ratchet_init_alice(sk: bytes, bob_spk_pub: bytes) -> RatchetState:
    """Initialize ratchet as the X3DH initiator.

    Alice generates a fresh DH ratchet keypair and performs the first root
    chain step, producing her initial sending chain key.  She cannot receive
    messages until Bob's first reply introduces his ratchet public key.

    Args:
        sk: 32-byte shared secret from X3DH.
        bob_spk_pub: 32-byte X25519 public key (Bob's signed prekey,
                     which doubles as his initial ratchet public key per §7.1).
    """
    dhs_priv, dhs_pub = generate_x25519_keypair()
    root_key, ck_send = _kdf_rk(sk, df(dhs_priv, bob_spk_pub))
    return RatchetState(
        dhs_priv=dhs_priv, dhs_pub=dhs_pub, dhr=bob_spk_pub,
        root_key=root_key, ck_send=ck_send, ck_recv=None,
        n_send=0, n_recv=0, pn=0,
    )


def ratchet_init_bob(sk: bytes, spk_priv: bytes, spk_pub: bytes) -> RatchetState:
    """Initialize ratchet as the X3DH responder.

    Bob uses his signed prekey as his initial ratchet keypair.  He has no
    sending or receiving chain until he processes Alice's first message,
    which triggers the first DH ratchet step.

    Args:
        sk: 32-byte shared secret from X3DH.
        spk_priv: 32-byte X25519 private key (Bob's signed prekey private).
        spk_pub: 32-byte X25519 public key  (Bob's signed prekey public).
    """
    return RatchetState(
        dhs_priv=spk_priv, dhs_pub=spk_pub, dhr=None,
        root_key=sk, ck_send=None, ck_recv=None,
        n_send=0, n_recv=0, pn=0,
    )


# ┌──────────────────────────────────────────────────────────────────┐
# │ Core ratchet operations  (Spec §3.4 / §3.5)                      │
# │                                                                  │
# │ These are PURE FUNCTIONS: they deep-copy the state on entry and  │
# │ return a new state object.  The caller decides whether to keep   │
# │ (persist) or discard (rollback) the result.                      │
# └──────────────────────────────────────────────────────────────────┘

def ratchet_encrypt(
    state: RatchetState, plaintext: bytes, ad_prefix: bytes,
) -> tuple[RatchetState, RatchetHeader, bytes]:
    """Encrypt a message.  Returns (new_state, header, ciphertext).

    The caller MUST persist new_state only after the message has been
    successfully submitted to the server.  If submission fails, discard
    new_state and reload from storage to retry.
    """
    state = copy.deepcopy(state)
    if state.ck_send is None:
        raise RatchetEncryptError("No sending chain key (has the session been initialized?)")
    state.ck_send, mk = _kdf_ck(state.ck_send)
    header = RatchetHeader(dh_pub=state.dhs_pub, pn=state.pn, n=state.n_send)
    state.n_send += 1
    ad = ad_prefix + _encode_header(header)
    ciphertext = _encrypt_message(mk, _pad(plaintext), ad)
    return state, header, ciphertext


def ratchet_decrypt(
    state: RatchetState, header: RatchetHeader, ciphertext: bytes, ad_prefix: bytes,
) -> tuple[RatchetState, bytes]:
    """Decrypt a message.  Returns (new_state, plaintext).

    On AEAD failure the original state is untouched — the caller simply
    discards the raised exception and keeps using the old state.
    """
    state = copy.deepcopy(state)

    # 1. Try skipped message keys (out-of-order messages)
    mk = _try_skipped_message_keys(state, header)
    if mk is not None:
        ad = ad_prefix + _encode_header(header)
        plaintext_padded = _decrypt_message(mk, ciphertext, ad)
        _purge_expired_skipped_keys(state)
        return state, _unpad(plaintext_padded)

    # 2. DH ratchet step if remote key changed
    if header.dh_pub != state.dhr:
        _skip_message_keys(state, header.pn)
        _dh_ratchet(state, header)

    # 3. Skip ahead in the current receiving chain
    _skip_message_keys(state, header.n)

    # 4. Derive the message key for this message
    if state.ck_recv is None:
        raise RatchetDecryptError("No receiving chain key")
    state.ck_recv, mk = _kdf_ck(state.ck_recv)
    state.n_recv += 1

    # 5. Decrypt
    ad = ad_prefix + _encode_header(header)
    plaintext_padded = _decrypt_message(mk, ciphertext, ad)

    # 6. Housekeeping
    _purge_expired_skipped_keys(state)
    _evict_oldest_chains(state)

    return state, _unpad(plaintext_padded)


# ── Internal helpers for ratchet_decrypt ────────────────────────────

def _try_skipped_message_keys(state: RatchetState, header: RatchetHeader) -> bytes | None:
    """Look up and consume a previously skipped message key.  Returns mk or None."""
    key = (header.dh_pub, header.n)
    entry = state.skipped.pop(key, None)
    if entry is None:
        return None
    mk, _stored_at = entry
    return mk


def _skip_message_keys(state: RatchetState, until: int) -> None:
    """Advance the receiving chain to `until`, storing skipped message keys.
    Raises if the gap exceeds MAX_SKIP (DoS protection)."""
    if state.ck_recv is None:
        return
    if until - state.n_recv > MAX_SKIP:
        raise RatchetDecryptError(
            f"Refusing to skip {until - state.n_recv} message keys (MAX_SKIP={MAX_SKIP})"
        )
    now = time.time()
    while state.n_recv < until:
        state.ck_recv, mk = _kdf_ck(state.ck_recv)
        state.skipped[(state.dhr, state.n_recv)] = (mk, now)
        state.n_recv += 1


def _dh_ratchet(state: RatchetState, header: RatchetHeader) -> None:
    """Perform a DH ratchet step: derive new receiving and sending chains."""
    state.pn = state.n_send
    state.n_send = 0
    state.n_recv = 0
    state.dhr = header.dh_pub
    state.root_key, state.ck_recv = _kdf_rk(state.root_key, df(state.dhs_priv, state.dhr))
    state.dhs_priv, state.dhs_pub = generate_x25519_keypair()
    state.root_key, state.ck_send = _kdf_rk(state.root_key, df(state.dhs_priv, state.dhr))


def _purge_expired_skipped_keys(state: RatchetState) -> None:
    """Remove skipped keys older than SKIPPED_KEY_TTL_SECONDS."""
    cutoff = time.time() - SKIPPED_KEY_TTL_SECONDS
    state.skipped = {k: v for k, v in state.skipped.items() if v[1] >= cutoff}


def _evict_oldest_chains(state: RatchetState) -> None:
    """If skipped keys span more than MAX_RECEIVER_CHAINS distinct remote
    DH public keys, evict all keys belonging to the oldest chain.
    "Oldest" is determined by the minimum stored_at timestamp among a chain's keys."""
    chains: dict[bytes, float] = {}
    for (dh_pub, _n), (_mk, stored_at) in state.skipped.items():
        if dh_pub not in chains or stored_at < chains[dh_pub]:
            chains[dh_pub] = stored_at
    while len(chains) > MAX_RECEIVER_CHAINS:
        oldest_dh = min(chains, key=chains.get)  # type: ignore[arg-type]
        state.skipped = {k: v for k, v in state.skipped.items() if k[0] != oldest_dh}
        del chains[oldest_dh]


# ┌──────────────────────────────────────────────────────────────────┐
# │ Sealed token encoding                                           │
# │                                                                  │
# │ The sealed_message field in the packet is an opaque string.     │
# │ Format:  "dr:" + base64( header_bytes(40) || ciphertext )       │
# │                                                                  │
# │ This means MessagingPacketProtocol and all packet dataclasses   │
# │ remain completely unchanged.                                     │
# └──────────────────────────────────────────────────────────────────┘

def _encode_sealed_token(header: RatchetHeader, ciphertext: bytes) -> str:
    payload = _encode_header(header) + ciphertext
    return _SEALED_PREFIX + base64.b64encode(payload).decode("ascii")


def _decode_sealed_token(token: str) -> tuple[RatchetHeader, bytes]:
    if not token.startswith(_SEALED_PREFIX):
        raise RatchetDecryptError(f"Expected sealed token prefix '{_SEALED_PREFIX}'")
    try:
        payload = base64.b64decode(token[len(_SEALED_PREFIX):], validate=True)
    except Exception as exc:
        raise RatchetDecryptError("Invalid base64 in sealed token") from exc
    if len(payload) < _HEADER_SIZE:
        raise RatchetDecryptError("Sealed token too short")
    header = _decode_header(payload[:_HEADER_SIZE])
    ciphertext = payload[_HEADER_SIZE:]
    return header, ciphertext


# ┌──────────────────────────────────────────────────────────────────┐
# │ High-level cipher  (replaces MessageCipher)                     │
# └──────────────────────────────────────────────────────────────────┘

class DoubleRatchetCipher:
    """Encrypt / decrypt chat messages using the Double Ratchet algorithm.

    This class owns a mutable RatchetState for one peer conversation.
    After every encrypt() or decrypt() call, the caller must persist
    the updated state via RatchetStateStore.

    Public API matches the old MessageCipher signature:
        encrypt(plaintext: str) -> str   (opaque sealed token)
        decrypt(sealed: str) -> str      (original plaintext)
    """

    def __init__(
        self,
        state: RatchetState,
        ik_local: bytes,
        ik_remote: bytes,
        is_initiator: bool,
    ) -> None:
        self._state = state
        self._ik_local = ik_local
        self._ik_remote = ik_remote
        self._is_initiator = is_initiator

    @property
    def state(self) -> RatchetState:
        return self._state

    @property
    def ik_local(self) -> bytes:
        return self._ik_local

    @property
    def ik_remote(self) -> bytes:
        return self._ik_remote

    @property
    def is_initiator(self) -> bool:
        return self._is_initiator

    def encrypt(self, plaintext: str) -> str:
        """Pad, ratchet-encrypt, and encode as a sealed token string."""
        new_state, header, ciphertext = ratchet_encrypt(
            self._state, plaintext.encode("utf-8"), self._ad_prefix(),
        )
        self._state = new_state
        return _encode_sealed_token(header, ciphertext)

    def decrypt(self, sealed: str) -> str:
        """Decode sealed token, ratchet-decrypt, unpad, and return plaintext.

        On AEAD failure, raises RatchetDecryptError.  The internal state is
        NOT advanced — the caller can safely retry or discard the message.
        """
        header, ciphertext = _decode_sealed_token(sealed)
        new_state, plaintext = ratchet_decrypt(
            self._state, header, ciphertext, self._ad_prefix(),
        )
        self._state = new_state
        return plaintext.decode("utf-8")

    def _ad_prefix(self) -> bytes:
        """AD prefix = IK_initiator(32) || IK_responder(32).
        Order is fixed per session: initiator's key always comes first,
        regardless of who is sending.  Both sides must agree."""
        if self._is_initiator:
            return self._ik_local + self._ik_remote
        return self._ik_remote + self._ik_local
