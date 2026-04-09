import base64

from tools.traffic_review.extract_ciphertext_streams import (
    HEADER_SIZE,
    bytes_to_bits,
    decode_sealed_message,
)
from tools.traffic_review.send_bulk_messages import build_message_text


def test_decode_sealed_message_splits_header_and_ciphertext() -> None:
    header = bytes(range(HEADER_SIZE))
    ciphertext = b"\xaa\xbb\xcc\xdd"
    sealed = "dr:" + base64.b64encode(header + ciphertext).decode("ascii")

    decoded = decode_sealed_message(sealed)

    assert decoded == (header, ciphertext)


def test_decode_sealed_message_rejects_invalid_prefix() -> None:
    assert decode_sealed_message("not-dr-token") is None


def test_bytes_to_bits_encodes_big_endian_bit_strings() -> None:
    assert bytes_to_bits(b"\xA0\x05") == "1010000000000101"


def test_build_message_text_fixed_mode_reuses_exact_text() -> None:
    assert build_message_text(mode="fixed", index=3, base_text="hello", lengths=[1]) == "hello"


def test_build_message_text_counter_mode_appends_counter() -> None:
    assert build_message_text(mode="counter", index=12, base_text="sample", lengths=[1]) == "sample-000012"


def test_build_message_text_length_sweep_mode_cycles_lengths() -> None:
    first = build_message_text(mode="length-sweep", index=0, base_text="unused", lengths=[2, 5])
    second = build_message_text(mode="length-sweep", index=1, base_text="unused", lengths=[2, 5])
    third = build_message_text(mode="length-sweep", index=2, base_text="unused", lengths=[2, 5])

    assert len(first) == 2
    assert len(second) == 5
    assert len(third) == 2
    assert first != third
