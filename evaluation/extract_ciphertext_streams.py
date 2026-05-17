#!/usr/bin/env python3
"""Extract ciphertext bitstreams from mitmproxy capture files."""

from __future__ import annotations

import argparse
import base64
import json
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

SEALED_PREFIX = "dr:"
HEADER_SIZE = 40
DEFAULT_SEQUENCE_BITS = 1_000_000
DEFAULT_OUTPUT_DIR_NAME = "ciphertext-streams"


@dataclass(frozen=True, slots=True)
class PacketCiphertext:
    flow_id: str
    transport: str
    direction: str
    path: str
    packet_type: str
    sealed_message: str
    header: bytes
    ciphertext: bytes

    @property
    def full_payload(self) -> bytes:
        return self.header + self.ciphertext


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path, help="Path to the input .mitm capture file.")
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=None,
        help=f"Directory to write extracted datasets. Defaults to <capture dir>/{DEFAULT_OUTPUT_DIR_NAME}.",
    )
    parser.add_argument(
        "--source",
        choices=("http-send", "ws-frames", "all"),
        default="http-send",
        help="Capture source to extract from. Defaults to outbound /packets/send requests.",
    )
    parser.add_argument(
        "--primary-dataset",
        choices=("message_packet", "message_with_x3dh_init_packet", "all"),
        default="message_packet",
        help="Packet family used for the primary ciphertext dataset.",
    )
    parser.add_argument(
        "--sequence-bits",
        type=int,
        default=DEFAULT_SEQUENCE_BITS,
        help="Bits per sequence file. Default: 1000000.",
    )
    args = parser.parse_args()

    packets = extract_ciphertexts(args.capture, source=args.source)
    output_dir = args.output_dir or (args.capture.parent / DEFAULT_OUTPUT_DIR_NAME)
    output_dir.mkdir(parents=True, exist_ok=True)

    binary_dir = output_dir / "binary"
    sequence_dir = output_dir / "sequences"
    control_dir = output_dir / "controls"
    binary_dir.mkdir(parents=True, exist_ok=True)
    sequence_dir.mkdir(parents=True, exist_ok=True)
    control_dir.mkdir(parents=True, exist_ok=True)

    manifests: dict[str, Any] = {
        "capture": str(args.capture),
        "source": args.source,
        "sequence_bits": args.sequence_bits,
        "total_packets": len(packets),
        "datasets": {},
        "packet_counts_by_type": _count_by_type(packets),
    }

    primary_packets = _filter_primary_packets(packets, args.primary_dataset)
    all_message_packets = [packet for packet in packets if packet.packet_type == "message_packet"]
    all_init_packets = [packet for packet in packets if packet.packet_type == "message_with_x3dh_init_packet"]

    datasets: dict[str, bytes] = {
        "primary_ciphertext_only": b"".join(packet.ciphertext for packet in primary_packets),
        "all_ciphertext_only": b"".join(packet.ciphertext for packet in packets),
        "message_packet_ciphertext_only": b"".join(packet.ciphertext for packet in all_message_packets),
        "message_with_x3dh_init_ciphertext_only": b"".join(packet.ciphertext for packet in all_init_packets),
        "all_full_sealed_payload": b"".join(packet.full_payload for packet in packets),
        "all_headers_only": b"".join(packet.header for packet in packets),
    }

    for dataset_name, raw_bytes in datasets.items():
        binary_path = binary_dir / f"{dataset_name}.bin"
        binary_path.write_bytes(raw_bytes)
        manifests["datasets"][dataset_name] = _write_sequence_files(
            raw_bytes,
            dataset_name=dataset_name,
            binary_path=binary_path,
            sequence_root=sequence_dir,
            sequence_bits=args.sequence_bits,
        )

    sealed_text_path = control_dir / "sealed_message_control.txt"
    sealed_text_path.write_text("\n".join(packet.sealed_message for packet in packets), encoding="utf-8")
    manifests["controls"] = {
        "sealed_message_control": {
            "path": str(sealed_text_path),
            "count": len(packets),
        }
    }

    packet_jsonl_path = output_dir / "extracted_packets.jsonl"
    with packet_jsonl_path.open("w", encoding="utf-8") as handle:
        for packet in packets:
            handle.write(
                json.dumps(
                    {
                        "flow_id": packet.flow_id,
                        "transport": packet.transport,
                        "direction": packet.direction,
                        "path": packet.path,
                        "packet_type": packet.packet_type,
                        "header_len": len(packet.header),
                        "ciphertext_len": len(packet.ciphertext),
                        "sealed_message_len": len(packet.sealed_message),
                    },
                    sort_keys=True,
                )
            )
            handle.write("\n")
    manifests["packet_index"] = str(packet_jsonl_path)

    manifest_path = output_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifests, indent=2, sort_keys=True), encoding="utf-8")
    (output_dir / "instructions.md").write_text(
        _render_instructions(
            source=args.source,
            primary_dataset=args.primary_dataset,
            sequence_bits=args.sequence_bits,
            manifest=manifests,
        ),
        encoding="utf-8",
    )

    print(f"Extracted {len(packets)} sealed packets from {args.capture}")
    print(f"Wrote datasets under {output_dir}")
    print(f"Primary dataset bytes: {len(datasets['primary_ciphertext_only'])}")
    print(f"Manifest: {manifest_path}")
    return 0


def extract_ciphertexts(capture_path: Path, *, source: str = "http-send") -> list[PacketCiphertext]:
    packets: list[PacketCiphertext] = []
    for flow in _iter_mitm_flows(capture_path):
        request = flow.request
        websocket = getattr(flow, "websocket", None)

        if source in {"http-send", "all"} and request.method == "POST" and request.path == "/packets/send":
            raw_request = _extract_http_message_text(request)
            packet = _packet_from_outer_payload(
                flow_id=flow.id,
                transport="http",
                direction="request",
                path=request.path,
                raw_text=raw_request,
            )
            if packet is not None:
                packets.append(packet)

        if websocket is not None and source in {"ws-frames", "all"}:
            for message in getattr(websocket, "messages", []):
                raw_frame = _extract_ws_message_text(message)
                packet = _packet_from_outer_payload(
                    flow_id=flow.id,
                    transport="ws",
                    direction="frame_out" if message.from_client else "frame_in",
                    path=request.path,
                    raw_text=raw_frame,
                )
                if packet is not None:
                    packets.append(packet)

    return packets


def _iter_mitm_flows(capture_path: Path):
    try:
        from mitmproxy import http, io
    except ImportError as exc:  # pragma: no cover - runtime dependency only
        raise RuntimeError(
            "mitmproxy is required to parse .mitm captures. "
            "Install mitmproxy in the Python environment used to run this script."
        ) from exc

    with capture_path.open("rb") as handle:
        reader = io.FlowReader(handle)
        for flow in reader.stream():
            if isinstance(flow, http.HTTPFlow):
                yield flow


def _packet_from_outer_payload(
    *,
    flow_id: str,
    transport: str,
    direction: str,
    path: str,
    raw_text: str,
) -> PacketCiphertext | None:
    if not raw_text:
        return None
    try:
        outer = json.loads(raw_text)
    except json.JSONDecodeError:
        return None
    if not isinstance(outer, dict):
        return None
    raw_payload = outer.get("payload")
    if not isinstance(raw_payload, str) or not raw_payload:
        return None
    try:
        packet = json.loads(raw_payload)
    except json.JSONDecodeError:
        return None
    if not isinstance(packet, dict):
        return None

    packet_type = packet.get("packet_type")
    sealed_message = packet.get("sealed_message")
    if not isinstance(packet_type, str) or not isinstance(sealed_message, str) or not sealed_message:
        return None
    decoded = decode_sealed_message(sealed_message)
    if decoded is None:
        return None
    header, ciphertext = decoded
    return PacketCiphertext(
        flow_id=flow_id,
        transport=transport,
        direction=direction,
        path=path,
        packet_type=packet_type,
        sealed_message=sealed_message,
        header=header,
        ciphertext=ciphertext,
    )


def decode_sealed_message(sealed_message: str) -> tuple[bytes, bytes] | None:
    if not sealed_message.startswith(SEALED_PREFIX):
        return None
    try:
        decoded = base64.b64decode(sealed_message[len(SEALED_PREFIX):], validate=True)
    except Exception:
        return None
    if len(decoded) < HEADER_SIZE:
        return None
    return decoded[:HEADER_SIZE], decoded[HEADER_SIZE:]


def _write_sequence_files(
    raw_bytes: bytes,
    *,
    dataset_name: str,
    binary_path: Path,
    sequence_root: Path,
    sequence_bits: int,
) -> dict[str, Any]:
    dataset_sequence_dir = sequence_root / dataset_name
    dataset_sequence_dir.mkdir(parents=True, exist_ok=True)

    bit_string = bytes_to_bits(raw_bytes)
    full_sequences = len(bit_string) // sequence_bits if sequence_bits > 0 else 0
    dropped_bits = len(bit_string) - (full_sequences * sequence_bits)
    sequence_files: list[str] = []

    for index in range(full_sequences):
        chunk = bit_string[index * sequence_bits : (index + 1) * sequence_bits]
        sequence_path = dataset_sequence_dir / f"{dataset_name}_{index + 1:04d}.txt"
        sequence_path.write_text(chunk, encoding="ascii")
        sequence_files.append(str(sequence_path))

    return {
        "binary_path": str(binary_path),
        "bytes": len(raw_bytes),
        "bits": len(bit_string),
        "full_sequences": full_sequences,
        "dropped_tail_bits": dropped_bits,
        "sequence_dir": str(dataset_sequence_dir),
        "sequence_files": sequence_files,
    }


def bytes_to_bits(raw_bytes: bytes) -> str:
    return "".join(f"{byte:08b}" for byte in raw_bytes)


def _extract_http_message_text(message) -> str:
    raw = message.raw_content or b""
    if not raw:
        return ""
    encoding = getattr(message, "encoding", None) or "utf-8"
    try:
        return raw.decode(encoding, errors="replace")
    except LookupError:
        return raw.decode("utf-8", errors="replace")


def _extract_ws_message_text(message) -> str:
    content = getattr(message, "content", b"")
    if isinstance(content, bytes):
        try:
            return content.decode("utf-8", errors="replace")
        except Exception:
            return ""
    if isinstance(content, str):
        return content
    return ""


def _filter_primary_packets(packets: list[PacketCiphertext], primary_dataset: str) -> list[PacketCiphertext]:
    if primary_dataset == "all":
        return list(packets)
    return [packet for packet in packets if packet.packet_type == primary_dataset]


def _count_by_type(packets: list[PacketCiphertext]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for packet in packets:
        counts[packet.packet_type] = counts.get(packet.packet_type, 0) + 1
    return counts


def _render_instructions(
    *,
    source: str,
    primary_dataset: str,
    sequence_bits: int,
    manifest: dict[str, Any],
) -> str:
    primary_info = manifest["datasets"]["primary_ciphertext_only"]
    return (
        "# Ciphertext Stream Extraction\n\n"
        f"- Capture source: `{source}`\n"
        f"- Primary dataset selection: `{primary_dataset}`\n"
        f"- Bits per sequence file: `{sequence_bits}`\n"
        f"- Extracted packets: `{manifest['total_packets']}`\n"
        f"- Primary dataset full sequences: `{primary_info['full_sequences']}`\n\n"
        "## Recommended dataset\n\n"
        "- Use `binary/primary_ciphertext_only.bin` as the main ciphertext-only corpus.\n"
        "- Use `binary/all_full_sealed_payload.bin` as a structural control.\n"
        "- Use `binary/all_headers_only.bin` as a protocol-header control.\n"
        "- Use `controls/sealed_message_control.txt` as a negative control; do not treat it as cryptographic evidence.\n\n"
        "## Important repo-specific notes\n\n"
        "- `sealed_message` is `dr:` plus base64 of `header(40 bytes) || ciphertext`.\n"
        "- The first 40 bytes are authenticated but intentionally not encrypted.\n"
        "- Chat plaintext is padded to 80-byte blocks before AES-256-GCM-SIV encryption.\n"
        "- If you want steady-state traffic, establish the session in both directions first so packets stop carrying repeated X3DH-init metadata.\n\n"
        "## Typical sequence expectation\n\n"
        "- Prefer at least 10 sequences of 1,000,000 bits each for the main dataset.\n"
        "- If `primary_ciphertext_only` has too few full sequences, capture more traffic and rerun extraction.\n"
    )


if __name__ == "__main__":
    raise SystemExit(main())
