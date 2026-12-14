#!/usr/bin/env python3
"""Deterministic validation for the C99 UART packet framing protocol."""

from __future__ import annotations

import argparse
import random
import re
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

PROJECT_ROOT = Path(__file__).resolve().parent
DEFAULT_SOURCE_DIR = PROJECT_ROOT
SOF = 0x7E
EOF = 0x7F
ESC = 0x7D
ESC_XOR = 0x20
MAX_PAYLOAD = 512
CRC_POLYNOMIAL = 0xEDB88320
CRC_KNOWN_VALUE = 0xCBF43926


@dataclass(frozen=True)
class CheckResult:
    check_id: str
    description: str
    passed: bool
    detail: str


class ValidationError(RuntimeError):
    """Raised when the harness itself cannot complete a deterministic check."""


def compile_cli(source_dir: Path, build_dir: Path) -> Path:
    """Compile the C99 protocol and CLI with warnings treated as errors."""
    source_dir = source_dir.resolve()
    source_uart = source_dir / "uart_packet"
    output = build_dir / "uart_cli"
    command = [
        "cc",
        "-std=c99",
        "-Wall",
        "-Wextra",
        "-Werror",
        "-pedantic",
        "-O2",
        str(source_uart / "protocol.c"),
        str(source_uart / "uart_cli.c"),
        "-o",
        str(output),
    ]
    result = subprocess.run(command, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise ValidationError(
            "C99 compilation failed:\n" + result.stdout + result.stderr
        )
    return output


def run_cli(
    binary: Path,
    arguments: Iterable[str],
    input_bytes: bytes = b"",
) -> subprocess.CompletedProcess[bytes]:
    """Run the compiled CLI with binary stdin and captured binary stdout."""
    return subprocess.run(
        [str(binary), *arguments],
        input=input_bytes,
        capture_output=True,
        check=False,
    )


def crc32(cli: Path, data: bytes) -> int:
    result = run_cli(cli, ["crc"], data)
    if result.returncode != 0:
        raise ValidationError(result.stderr.decode("utf-8", errors="replace"))
    match = re.search(rb"CRC32=0x([0-9A-Fa-f]{8})", result.stdout)
    if match is None:
        raise ValidationError("CRC CLI output did not contain CRC32=...")
    return int(match.group(1), 16)


def encode_packet(cli: Path, sequence: int, payload: bytes) -> bytes:
    if not 0 <= sequence <= 0xFFFF:
        raise ValueError("sequence must fit uint16")
    if len(payload) > MAX_PAYLOAD:
        raise ValueError("payload exceeds protocol maximum")
    result = run_cli(cli, ["encode", str(sequence)], payload)
    if result.returncode != 0:
        raise ValidationError(result.stderr.decode("utf-8", errors="replace"))
    return result.stdout


def invalid_escape_frame(
    cli: Path,
    payload: bytes,
    replacement: bytes,
) -> bytes:
    """Replace the first payload byte with a non-canonical escape sequence."""
    if not payload:
        raise ValueError("payload must contain at least one byte")
    sequence = 0x1234
    wire = bytearray(encode_packet(cli, sequence, payload))
    payload_wire_position = payload_wire_index(sequence, payload, 0)
    encoded_length = 2 if payload[0] in (SOF, EOF, ESC) else 1
    replacement_start = payload_wire_position - (encoded_length - 1)
    wire[replacement_start : replacement_start + encoded_length] = replacement
    return bytes(wire)


def parse_stream(
    cli: Path,
    stream: bytes,
    chunk_size: int | None = None,
) -> tuple[list[tuple[int, bytes]], dict[str, int]]:
    """Parse a stream and return packets plus the CLI's bounded-parser stats."""
    arguments = ["parse"]
    if chunk_size is not None:
        arguments.append(str(chunk_size))
    result = run_cli(cli, arguments, stream)
    if result.returncode != 0:
        raise ValidationError(result.stderr.decode("utf-8", errors="replace"))
    output = result.stdout.decode("ascii")
    packets: list[tuple[int, bytes]] = []
    for line in output.splitlines():
        if not line.startswith("PACKET "):
            continue
        match = re.fullmatch(
            r"PACKET seq=(\d+) length=(\d+) payload=([0-9a-f]*)", line
        )
        if match is None:
            raise ValidationError(f"unrecognised packet output: {line}")
        payload_length = int(match.group(2))
        payload_hex = match.group(3)
        if len(payload_hex) != payload_length * 2:
            raise ValidationError("packet output length did not match payload bytes")
        packets.append((int(match.group(1)), bytes.fromhex(payload_hex)))

    stats_line = next(
        (line for line in output.splitlines() if line.startswith("STATS ")), None
    )
    if stats_line is None:
        raise ValidationError("parse CLI output did not contain STATS")
    stats: dict[str, int] = {}
    for key, value in re.findall(r"(\w+)=(\d+)", stats_line):
        stats[key] = int(value)
    return packets, stats


def payload_wire_index(sequence: int, payload: bytes, payload_index: int) -> int:
    """Return the wire-byte index of the transformed payload byte."""
    body = (
        sequence.to_bytes(2, "little")
        + len(payload).to_bytes(2, "little")
        + payload
    )
    wire_index = 1  # SOF
    for body_index, body_byte in enumerate(body):
        escaped_length = 2 if body_byte in (SOF, EOF, ESC) else 1
        if body_index == 4 + payload_index:
            # A reserved payload byte occupies ESC followed by the transformed
            # byte. Mutate the transformed byte, never the escape marker.
            return wire_index + 1 if escaped_length == 2 else wire_index
        wire_index += escaped_length
    raise IndexError(payload_index)


def select_clearable_payload_bit(
    wire: bytearray,
    sequence: int,
    payload: bytes,
    rng: random.Random,
) -> tuple[int, int]:
    """Select an encoded payload byte and one set bit that can be cleared."""
    payload_indices = list(range(len(payload)))
    rng.shuffle(payload_indices)
    for payload_index in payload_indices:
        wire_index = payload_wire_index(sequence, payload, payload_index)
        encoded_byte = wire[wire_index]
        set_bits = [
            bit_index
            for bit_index in range(8)
            if encoded_byte & (1 << bit_index)
        ]
        if set_bits:
            return wire_index, rng.choice(set_bits)
    raise ValueError("payload has no encoded byte with a clearable set bit")


def _record(
    results: list[CheckResult],
    metrics: dict[str, int | str],
    check_id: str,
    description: str,
    passed: bool,
    detail: str,
) -> None:
    results.append(CheckResult(check_id, description, passed, detail))
    metrics[f"{check_id.lower()}_passed"] = int(passed)


def run_checks(
    source_dir: Path = DEFAULT_SOURCE_DIR,
) -> tuple[list[CheckResult], dict[str, int | str]]:
    """Run all deterministic checks and return results plus headline metrics."""
    results: list[CheckResult] = []
    metrics: dict[str, int | str] = {}

    with tempfile.TemporaryDirectory(prefix="uart-packetizer-") as temporary:
        cli = compile_cli(source_dir, Path(temporary))

        known_crc = crc32(cli, b"123456789")
        _record(
            results,
            metrics,
            "C01",
            "CRC-32/ISO-HDLC known vector",
            known_crc == CRC_KNOWN_VALUE,
            f"0x{known_crc:08X}",
        )
        metrics["crc_known_vector"] = f"0x{known_crc:08X}"

        normal_sequence = 0x1234
        normal_payload = b"sensor=INA219;mode=sample"
        normal_wire = encode_packet(cli, normal_sequence, normal_payload)
        normal_packets, normal_stats = parse_stream(cli, normal_wire)
        normal_ok = normal_packets == [(normal_sequence, normal_payload)]
        normal_ok = normal_ok and normal_stats["packets_emitted"] == 1
        _record(
            results,
            metrics,
            "F01",
            "normal packet round trip",
            normal_ok,
            f"sequence=0x{normal_sequence:04X}, bytes={len(normal_wire)}",
        )

        reserved_payload = bytes(range(256))
        reserved_wire = encode_packet(cli, 0x00AA, reserved_payload)
        reserved_packets, reserved_stats = parse_stream(cli, reserved_wire)
        reserved_ok = reserved_packets == [(0x00AA, reserved_payload)]
        reserved_ok = reserved_ok and reserved_stats["packets_emitted"] == 1
        _record(
            results,
            metrics,
            "F02",
            "all byte values survive escaping",
            reserved_ok,
            f"payload_bytes={len(reserved_payload)}",
        )
        metrics["reserved_payload_bytes"] = len(reserved_payload)
        metrics["max_reserved_byte_wire_expansion"] = 2

        empty_wire = encode_packet(cli, 0, b"")
        maximum_wire = encode_packet(cli, 0xFFFF, bytes(range(256)) * 2)
        empty_packets, _ = parse_stream(cli, empty_wire)
        maximum_packets, _ = parse_stream(cli, maximum_wire)
        bounds_ok = empty_packets == [(0, b"")]
        bounds_ok = bounds_ok and maximum_packets == [
            (0xFFFF, bytes(range(256)) * 2)
        ]
        maximum_bytes = len(maximum_packets[0][1]) if maximum_packets else 0
        _record(
            results,
            metrics,
            "F03",
            "empty and maximum payload boundaries",
            bounds_ok,
            f"empty={len(empty_packets)}, maximum={maximum_bytes}",
        )
        metrics["maximum_payload_bytes"] = MAX_PAYLOAD

        chunk_source = [
            (index & 0xFFFF, bytes((index + offset) & 0xFF for offset in range(9)))
            for index in range(60)
        ]
        chunk_stream = b"".join(
            encode_packet(cli, sequence, payload)
            for sequence, payload in chunk_source
        )
        chunk_results = []
        for chunk_size in (1, 7):
            packets, _ = parse_stream(cli, chunk_stream, chunk_size=chunk_size)
            chunk_results.append(packets == chunk_source)
        _record(
            results,
            metrics,
            "F04",
            "incremental parsing across chunk boundaries",
            all(chunk_results),
            f"frames={len(chunk_source)}, chunk_sizes=1,7",
        )
        metrics["chunk_boundary_frames"] = len(chunk_source)

        corrupt_wire = bytearray(encode_packet(cli, 7, b"abc"))
        corrupt_wire[5] ^= 0x01
        corrupt_packets, corrupt_stats = parse_stream(cli, bytes(corrupt_wire))
        corrupt_ok = not corrupt_packets and corrupt_stats["crc_errors"] == 1
        _record(
            results,
            metrics,
            "X01",
            "payload bit corruption is rejected by CRC",
            corrupt_ok,
            f"packets={len(corrupt_packets)}, crc_errors={corrupt_stats['crc_errors']}",
        )

        length_wire = bytearray(encode_packet(cli, 8, b"abc"))
        length_wire[3] = 2
        length_packets, length_stats = parse_stream(cli, bytes(length_wire))
        length_ok = not length_packets and length_stats["length_errors"] == 1
        _record(
            results,
            metrics,
            "X02",
            "declared-length mismatch is rejected",
            length_ok,
            f"packets={len(length_packets)}, length_errors={length_stats['length_errors']}",
        )

        oversized_result = run_cli(cli, ["encode", "1"], b"x" * (MAX_PAYLOAD + 1))
        oversized_ok = oversized_result.returncode != 0 and not oversized_result.stdout
        _record(
            results,
            metrics,
            "X03",
            "encoder rejects oversized payload",
            oversized_ok,
            f"input_bytes={MAX_PAYLOAD + 1}, exit_code={oversized_result.returncode}",
        )

        oversized_stream = bytes([SOF]) + b"A" * 600 + bytes([EOF])
        oversized_packets, oversized_stats = parse_stream(cli, oversized_stream)
        oversized_stream_ok = not oversized_packets
        oversized_stream_ok = oversized_stream_ok and oversized_stats["oversize_errors"] == 1
        oversized_stream_ok = oversized_stream_ok and oversized_stats["max_buffer_used"] == 520
        _record(
            results,
            metrics,
            "X04",
            "receiver bounds an oversized raw frame",
            oversized_stream_ok,
            (
                f"oversize_errors={oversized_stats['oversize_errors']}, "
                f"max_buffer_used={oversized_stats['max_buffer_used']}"
            ),
        )
        metrics["parser_buffer_capacity_bytes"] = MAX_PAYLOAD + 8

        malformed_escape = bytes([SOF, ESC, EOF])
        malformed_packets, malformed_stats = parse_stream(cli, malformed_escape)
        malformed_ok = not malformed_packets
        malformed_ok = malformed_ok and malformed_stats["escape_errors"] == 1
        _record(
            results,
            metrics,
            "X05",
            "trailing escape is rejected",
            malformed_ok,
            f"escape_errors={malformed_stats['escape_errors']}",
        )

        noncanonical_frames = [
            invalid_escape_frame(cli, bytes([0x5D]), bytes([ESC, ESC])),
            invalid_escape_frame(cli, bytes([0x61]), bytes([ESC, 0x41])),
        ]
        noncanonical_packets: list[tuple[int, bytes]] = []
        noncanonical_escape_errors = 0
        for noncanonical_frame in noncanonical_frames:
            decoded_packets, decoded_stats = parse_stream(cli, noncanonical_frame)
            noncanonical_packets.extend(decoded_packets)
            noncanonical_escape_errors += decoded_stats["escape_errors"]
        noncanonical_ok = not noncanonical_packets
        noncanonical_ok = noncanonical_ok and noncanonical_escape_errors == 2
        _record(
            results,
            metrics,
            "X06",
            "non-canonical escape continuations are rejected",
            noncanonical_ok,
            (
                f"packets={len(noncanonical_packets)}, "
                f"escape_errors={noncanonical_escape_errors}"
            ),
        )

        valid_after_truncation = encode_packet(cli, 0x2222, b"recovered")
        truncated_stream = encode_packet(cli, 0x1111, b"partial")[:-1]
        truncated_stream += valid_after_truncation
        truncated_packets, truncated_stats = parse_stream(cli, truncated_stream)
        truncated_ok = truncated_packets == [(0x2222, b"recovered")]
        truncated_ok = truncated_ok and truncated_stats["framing_errors"] == 1
        _record(
            results,
            metrics,
            "R01",
            "receiver resynchronizes after a truncated frame",
            truncated_ok,
            f"recovered={len(truncated_packets)}, framing_errors={truncated_stats['framing_errors']}",
        )

        clipped_packet = encode_packet(cli, 0x3333, bytes(range(80)))
        clipped_prefix = clipped_packet[: max(1, len(clipped_packet) // 2)]
        valid_after_clip = encode_packet(cli, 0x4444, b"after-clip")
        clipped_packets, clipped_stats = parse_stream(
            cli, clipped_prefix + valid_after_clip
        )
        clip_resync_ok = clipped_packets == [(0x4444, b"after-clip")]
        clip_resync_ok = clip_resync_ok and clipped_stats["framing_errors"] == 1
        _record(
            results,
            metrics,
            "R02",
            "receiver resynchronizes after a prefix-truncated frame",
            clip_resync_ok,
            f"recovered={len(clipped_packets)}, framing_errors={clipped_stats['framing_errors']}",
        )

        bit_rng = random.Random(1307)
        drop_frame_count = 300
        dropped_indices = set(bit_rng.sample(range(drop_frame_count), 30))
        bit_stream = bytearray()
        expected_clean_packets: list[tuple[int, bytes]] = []
        bit_drop_payloads: list[tuple[int, bytes]] = []
        for index in range(drop_frame_count):
            payload = bytes((index * 37 + offset) & 0xFF for offset in range(16))
            wire = bytearray(encode_packet(cli, index, payload))
            if index in dropped_indices:
                wire_index, bit_index = select_clearable_payload_bit(
                    wire, index, payload, bit_rng
                )
                wire[wire_index] &= 0xFF ^ (1 << bit_index)
            else:
                expected_clean_packets.append((index, payload))
            bit_stream.extend(wire)
            bit_drop_payloads.append((index, payload))
        bit_packets, bit_stats = parse_stream(cli, bytes(bit_stream))
        bit_ok = bit_packets == expected_clean_packets
        bit_ok = bit_ok and bit_stats["packets_emitted"] == 270
        bit_ok = bit_ok and bit_stats["crc_errors"] == 30
        _record(
            results,
            metrics,
            "B01",
            "single data-bit clears reject affected frames",
            bit_ok,
            (
                f"recovered={len(bit_packets)}, crc_errors={bit_stats['crc_errors']}"
            ),
        )
        metrics["bit_drop_frames_sent"] = drop_frame_count
        metrics["bit_drop_frames_recovered"] = len(bit_packets)
        metrics["bit_drop_frames_rejected"] = bit_stats["crc_errors"]

        clip_rng = random.Random(2207)
        clipping_frame_count = 120
        clipping_stream = bytearray()
        clipping_expected: list[tuple[int, bytes]] = []
        for index in range(clipping_frame_count):
            payload = bytes((index * 19 + offset) & 0xFF for offset in range(16))
            wire = encode_packet(cli, 0x8000 + index, payload)
            if index % 2 == 0:
                cut = clip_rng.randrange(1, len(wire) - 1)
                clipping_stream.extend(wire[:cut])
            else:
                clipping_stream.extend(wire)
                clipping_expected.append((0x8000 + index, payload))
        clipping_packets, clipping_stats = parse_stream(cli, bytes(clipping_stream))
        clipping_ok = clipping_packets == clipping_expected
        clipping_ok = clipping_ok and clipping_stats["packets_emitted"] == 60
        clipping_ok = clipping_ok and clipping_stats["framing_errors"] == 60
        _record(
            results,
            metrics,
            "B02",
            "tail-truncation sweep recovers following clean frames",
            clipping_ok,
            (
                f"recovered={len(clipping_packets)}, "
                f"framing_errors={clipping_stats['framing_errors']}"
            ),
        )
        metrics["clipping_frames_sent"] = clipping_frame_count
        metrics["clipping_frames_recovered"] = len(clipping_packets)
        metrics["clipping_frames_discarded"] = clipping_frame_count - len(clipping_packets)

        fuzz_rng = random.Random(3307)
        fuzz_bytes = fuzz_rng.randbytes(65536)
        fuzz_packets, fuzz_stats = parse_stream(cli, fuzz_bytes, chunk_size=257)
        fuzz_ok = not fuzz_packets and fuzz_stats["max_buffer_used"] <= MAX_PAYLOAD + 8
        _record(
            results,
            metrics,
            "Z01",
            "deterministic random-byte input stays bounded",
            fuzz_ok,
            (
                f"bytes={len(fuzz_bytes)}, packets={len(fuzz_packets)}, "
                f"max_buffer_used={fuzz_stats['max_buffer_used']}"
            ),
        )
        metrics["fuzz_input_bytes"] = len(fuzz_bytes)
        metrics["fuzz_packets_emitted"] = len(fuzz_packets)

    return results, metrics


def print_report(
    results: list[CheckResult],
    metrics: dict[str, int | str],
) -> None:
    print("UART Packetizer & CRC-32 - deterministic C99 validation")
    print("configuration: synthetic framed byte streams; no hardware or capture")
    print("protocol: SOF=0x7E EOF=0x7F ESC=0x7D ESC_XOR=0x20")
    print("fields: sequence=2 bytes LE, length=2 bytes LE, CRC-32=4 bytes LE")
    print(
        "CRC-32/ISO-HDLC: normal_polynomial=0x04C11DB7 "
        f"reversed_polynomial=0x{CRC_POLYNOMIAL:08X} "
        "init/final_xor=0xFFFFFFFF "
        f"max_payload={MAX_PAYLOAD} bytes"
    )
    print("[1] Protocol primitives and boundaries")
    print("[2] Corruption, bounds, and malformed-input rejection")
    print("[3] Resynchronisation and deterministic fault sweeps")
    for result in results:
        status = "PASS" if result.passed else "FAIL"
        print(f"  {result.check_id} {result.description:<58s} {result.detail:<34s} {status}")
    for key, value in metrics.items():
        print(f"METRIC {key} {value}")
    passed_count = sum(result.passed for result in results)
    print(f"{passed_count}/{len(results)} checks passed")
    if passed_count != len(results):
        raise ValidationError(f"{len(results) - passed_count} validation checks failed")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--source-dir",
        type=Path,
        default=DEFAULT_SOURCE_DIR,
        help="project source root containing uart_packet/",
    )
    arguments = parser.parse_args()
    try:
        results, metrics = run_checks(arguments.source_dir)
        print_report(results, metrics)
    except (OSError, ValidationError, ValueError) as error:
        print(f"FATAL {error}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
