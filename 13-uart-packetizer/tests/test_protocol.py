"""Unit and regression tests for the C99 UART packet protocol."""

from __future__ import annotations

import random
import zlib
from pathlib import Path

import pytest

import main

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SOF = 0x7E
EOF = 0x7F
ESC = 0x7D
MAX_PAYLOAD = 512


@pytest.fixture(scope="session")
def cli(tmp_path_factory: pytest.TempPathFactory) -> Path:
    build_dir = tmp_path_factory.mktemp("uart-c-build")
    return main.compile_cli(PROJECT_ROOT, build_dir)


def encode(cli: Path, sequence: int, payload: bytes = b"") -> bytes:
    return main.encode_packet(cli, sequence, payload)


def parse(
    cli: Path,
    stream: bytes,
    chunk_size: int | None = None,
) -> tuple[list[tuple[int, bytes]], dict[str, int]]:
    return main.parse_stream(cli, stream, chunk_size=chunk_size)


def test_crc_matches_known_iso_hdlc_vector(cli: Path) -> None:
    assert main.crc32(cli, b"123456789") == 0xCBF43926


def test_crc_of_empty_input_is_zero(cli: Path) -> None:
    assert main.crc32(cli, b"") == 0


@pytest.mark.parametrize("length", [1, 7, 31, 256, 1024, 65536])
def test_crc_matches_zlib_for_multiple_lengths(cli: Path, length: int) -> None:
    data = bytes((index * 29) & 0xFF for index in range(length))
    assert main.crc32(cli, data) == zlib.crc32(data)


def test_normal_packet_round_trip(cli: Path) -> None:
    packet = (0x1234, b"sensor=INA219;mode=sample")
    packets, stats = parse(cli, encode(cli, *packet))
    assert packets == [packet]
    assert stats["packets_emitted"] == 1
    assert stats["crc_errors"] == 0
    assert stats["length_errors"] == 0


def test_every_byte_value_survives_escaping(cli: Path) -> None:
    payload = bytes(range(256))
    packets, stats = parse(cli, encode(cli, 0x00AA, payload))
    assert packets == [(0x00AA, payload)]
    assert stats["packets_emitted"] == 1


def test_reserved_delimiters_are_escaped_on_wire(cli: Path) -> None:
    wire = encode(cli, 1, bytes([SOF, EOF, ESC]))
    assert bytes([ESC, SOF ^ 0x20, ESC, EOF ^ 0x20, ESC, ESC ^ 0x20]) in wire


def test_empty_payload_is_valid(cli: Path) -> None:
    packets, stats = parse(cli, encode(cli, 0))
    assert packets == [(0, b"")]
    assert stats["packets_emitted"] == 1


def test_maximum_payload_round_trips(cli: Path) -> None:
    payload = bytes(range(256)) * 2
    packets, _ = parse(cli, encode(cli, 0xFFFF, payload))
    assert packets == [(0xFFFF, payload)]


def test_encoder_rejects_one_byte_over_maximum(cli: Path) -> None:
    result = main.run_cli(cli, ["encode", "1"], b"x" * (MAX_PAYLOAD + 1))
    assert result.returncode != 0
    assert result.stdout == b""


def test_sequence_uses_little_endian_wire_order(cli: Path) -> None:
    wire = encode(cli, 0x1234, b"")
    assert wire[1:3] == b"\x34\x12"


@pytest.mark.parametrize("chunk_size", [1, 2, 3, 7, 13, 257, 4096])
def test_parser_accepts_arbitrary_chunk_boundaries(
    cli: Path, chunk_size: int
) -> None:
    source = [
        (index, bytes((index + offset) & 0xFF for offset in range(11)))
        for index in range(25)
    ]
    stream = b"".join(encode(cli, *packet) for packet in source)
    packets, _ = parse(cli, stream, chunk_size=chunk_size)
    assert packets == source


def test_payload_corruption_is_rejected_by_crc(cli: Path) -> None:
    wire = bytearray(encode(cli, 7, b"abc"))
    wire[5] ^= 0x01
    packets, stats = parse(cli, bytes(wire))
    assert packets == []
    assert stats["crc_errors"] == 1


def test_sequence_corruption_is_rejected_by_crc(cli: Path) -> None:
    wire = bytearray(encode(cli, 7, b"abc"))
    wire[1] ^= 0x80
    packets, stats = parse(cli, bytes(wire))
    assert packets == []
    assert stats["crc_errors"] == 1


def test_declared_length_too_high_is_rejected(cli: Path) -> None:
    wire = bytearray(encode(cli, 7, b"abc"))
    wire[3] = 4
    packets, stats = parse(cli, bytes(wire))
    assert packets == []
    assert stats["length_errors"] == 1


def test_declared_length_too_low_is_rejected(cli: Path) -> None:
    wire = bytearray(encode(cli, 7, b"abc"))
    wire[3] = 2
    packets, stats = parse(cli, bytes(wire))
    assert packets == []
    assert stats["length_errors"] == 1


@pytest.mark.parametrize(
    ("payload", "replacement"),
    [
        (bytes([0x5D]), bytes([ESC, ESC])),
        (bytes([0x61]), bytes([ESC, 0x41])),
    ],
)
def test_noncanonical_escape_continuation_is_rejected(
    cli: Path,
    payload: bytes,
    replacement: bytes,
) -> None:
    wire = main.invalid_escape_frame(cli, payload, replacement)
    packets, stats = parse(cli, wire)
    assert packets == []
    assert stats["escape_errors"] == 1
    assert stats["framing_errors"] == 1


def test_reserved_payload_bit_clear_keeps_escape_marker(cli: Path) -> None:
    payload = bytes([SOF, EOF, ESC])
    wire = bytearray(encode(cli, 1, payload))
    payload_index = 0
    wire_index = main.payload_wire_index(1, payload, payload_index)
    assert wire[wire_index - 1] == ESC
    set_bits = [bit for bit in range(8) if wire[wire_index] & (1 << bit)]
    wire[wire_index] &= 0xFF ^ (1 << set_bits[0])
    assert wire[wire_index - 1] == ESC
    packets, stats = parse(cli, bytes(wire))
    assert packets == []
    assert stats["escape_errors"] == 1
    assert stats["framing_errors"] == 1


def test_clearable_bit_selection_skips_zero_byte(cli: Path) -> None:
    payload = bytes([0x00, 0xFF])
    wire = bytearray(encode(cli, 1, payload))
    wire_index, bit_index = main.select_clearable_payload_bit(
        wire, 1, payload, random.Random(7)
    )
    assert wire_index == main.payload_wire_index(1, payload, 1)
    assert wire[wire_index] & (1 << bit_index)


def test_trailing_escape_before_eof_is_rejected(cli: Path) -> None:
    packets, stats = parse(cli, bytes([SOF, ESC, EOF]))
    assert packets == []
    assert stats["escape_errors"] == 1
    assert stats["framing_errors"] == 1


def test_escape_at_end_of_stream_is_rejected(cli: Path) -> None:
    packets, stats = parse(cli, bytes([SOF, ESC]))
    assert packets == []
    assert stats["escape_errors"] == 1
    assert stats["framing_errors"] == 1


def test_unexpected_sof_resynchronizes_at_next_frame(cli: Path) -> None:
    valid = encode(cli, 0x2222, b"recovered")
    damaged = encode(cli, 0x1111, b"partial")
    packets, stats = parse(cli, damaged[:5] + bytes([SOF]) + valid)
    assert packets == [(0x2222, b"recovered")]
    assert stats["framing_errors"] >= 1


def test_truncated_frame_does_not_poison_next_frame(cli: Path) -> None:
    truncated = encode(cli, 0x1111, b"partial")[:-1]
    valid = encode(cli, 0x2222, b"recovered")
    packets, stats = parse(cli, truncated + valid)
    assert packets == [(0x2222, b"recovered")]
    assert stats["framing_errors"] == 1


def test_prefix_truncated_frame_does_not_poison_next_frame(cli: Path) -> None:
    clipped = encode(cli, 0x1111, bytes(range(80)))[:12]
    valid = encode(cli, 0x2222, b"recovered")
    packets, stats = parse(cli, clipped + valid)
    assert packets == [(0x2222, b"recovered")]
    assert stats["framing_errors"] == 1


def test_single_data_bit_clear_is_rejected_and_clean_frames_survive(
    cli: Path,
) -> None:
    rng = random.Random(1307)
    source = [
        (index, bytes((index * 37 + offset) & 0xFF for offset in range(16)))
        for index in range(40)
    ]
    dropped = set(rng.sample(range(len(source)), 4))
    stream = bytearray()
    expected = []
    for index, payload in source:
        wire = bytearray(encode(cli, index, payload))
        if index in dropped:
            wire_index, bit_index = main.select_clearable_payload_bit(
                wire, index, payload, rng
            )
            wire[wire_index] &= 0xFF ^ (1 << bit_index)
        else:
            expected.append((index, payload))
        stream.extend(wire)
    packets, stats = parse(cli, bytes(stream))
    assert packets == expected
    assert stats["crc_errors"] == len(dropped)


def test_tail_truncation_sweep_recovers_only_complete_frames(cli: Path) -> None:
    source = [
        (0x8000 + index, bytes((index * 19 + offset) & 0xFF for offset in range(16)))
        for index in range(20)
    ]
    stream = bytearray()
    expected = []
    for index, packet in enumerate(source):
        wire = encode(cli, *packet)
        if index % 2 == 0:
            stream.extend(wire[: len(wire) // 2])
        else:
            stream.extend(wire)
            expected.append(packet)
    packets, stats = parse(cli, bytes(stream))
    assert packets == expected
    assert stats["framing_errors"] == 10


def test_random_bytes_do_not_crash_or_emit_invalid_packets(cli: Path) -> None:
    fuzz = random.Random(3307).randbytes(65536)
    packets, stats = parse(cli, fuzz, chunk_size=257)
    assert packets == []
    assert stats["max_buffer_used"] <= MAX_PAYLOAD + 8


def test_oversized_raw_frame_stays_within_buffer_capacity(cli: Path) -> None:
    packets, stats = parse(cli, bytes([SOF]) + b"A" * 600 + bytes([EOF]))
    assert packets == []
    assert stats["oversize_errors"] == 1
    assert stats["max_buffer_used"] == MAX_PAYLOAD + 8


def test_parser_does_not_leak_state_after_bad_frame(cli: Path) -> None:
    valid = encode(cli, 0x4444, b"clean")
    stream = bytes([SOF, ESC, EOF]) + valid
    packets, stats = parse(cli, stream)
    assert packets == [(0x4444, b"clean")]
    assert stats["escape_errors"] == 1


def test_cli_help_exits_successfully(cli: Path) -> None:
    result = main.run_cli(cli, ["--help"])
    assert result.returncode == 0
    assert b"usage:" in result.stdout


def test_cli_rejects_invalid_command(cli: Path) -> None:
    result = main.run_cli(cli, ["not-a-command"])
    assert result.returncode != 0
    assert b"usage:" in result.stdout
