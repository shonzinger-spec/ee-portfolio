"""Frame parsing: MBAP fields, per-FC rules, exceptions, bounds."""

import pytest

from modbus_tcp.frames import (EXCEPTION_NAMES, FUNCTION_NAMES, hex_to_bytes,
                               parse_frame)


def _frame(tid=1, proto=0, length=None, unit=1, pdu=b"\x03\x00\x00\x00\x02"):
    if length is None:
        length = 1 + len(pdu)
    return (tid.to_bytes(2, "big") + proto.to_bytes(2, "big")
            + length.to_bytes(2, "big") + bytes([unit]) + pdu)


def test_fc3_request_parses():
    pf = parse_frame(_frame(pdu=b"\x03\x00\x00\x00\x02"))
    assert pf.valid and pf.tid == 1 and pf.protocol_id == 0
    assert pf.function_code == 3 and pf.direction == "request"
    assert pf.quantity == 2 and pf.errors == []


def test_fc3_response_parses_with_values():
    pf = parse_frame(_frame(pdu=b"\x03\x04\x00\x64\x01\xf4"))
    assert pf.valid and pf.direction == "response"
    assert pf.quantity == 2
    assert pf.register_values == (100, 500)


def test_protocol_id_enforced():
    pf = parse_frame(_frame(proto=7))
    assert not pf.valid and "BAD_PROTOCOL_ID" in pf.errors


def test_length_mismatch_flagged():
    # a frame carrying MORE bytes than its length field claims: trailing
    # bytes -> BAD_LENGTH (an over-long length claim reads as TRUNCATED,
    # covered by test_truncated_flagged)
    pf = parse_frame(_frame(pdu=b"\x03\x00\x00\x00\x02\xaa\xbb",
                            length=1 + 5))
    assert not pf.valid and "BAD_LENGTH" in pf.errors


def test_truncated_flagged():
    pf = parse_frame(_frame(pdu=b"\x03\x00\x00\x00\x02")[:9])
    assert not pf.valid and "TRUNCATED" in pf.errors
    pf2 = parse_frame(b"\x00\x01\x00\x00")
    assert not pf2.valid and "TRUNCATED" in pf2.errors


def test_unsupported_function_code():
    pf = parse_frame(_frame(pdu=b"\x41\x00\x00\x00\x02"))
    assert not pf.valid and "BAD_FUNCTION_CODE" in pf.errors


@pytest.mark.parametrize("fc,qty,valid", [
    (1, 2000, True), (1, 2001, False), (1, 0, False),
    (3, 125, True), (3, 126, False),
    (4, 125, True), (4, 126, False),
])
def test_quantity_bounds(fc, qty, valid):
    pdu = bytes([fc]) + (0).to_bytes(2, "big") + qty.to_bytes(2, "big")
    pf = parse_frame(_frame(pdu=pdu))
    assert pf.valid == valid
    if not valid:
        assert "BAD_FC_DATA" in pf.errors


def test_fc5_coil_states():
    assert parse_frame(_frame(pdu=b"\x05\x00\x06\xff\x00")).valid
    assert parse_frame(_frame(pdu=b"\x05\x00\x06\x00\x00")).valid
    bad = parse_frame(_frame(pdu=b"\x05\x00\x06\x12\x34"))
    assert not bad.valid and "BAD_FC_DATA" in bad.errors


def test_fc16_byte_count_mismatch():
    pdu = bytes([16]) + (0).to_bytes(2, "big") + (2).to_bytes(2, "big") \
        + bytes([5]) + b"\x00\x01\x00\x02"
    pf = parse_frame(_frame(pdu=pdu))
    assert not pf.valid and "BAD_FC_DATA" in pf.errors


def test_exception_frames():
    pf = parse_frame(_frame(pdu=b"\x83\x02"))
    assert pf.valid and pf.is_exception and pf.exception_code == 2
    assert pf.direction == "exception"
    assert pf.function_code == 3
    bad = parse_frame(_frame(pdu=b"\x83\x7f"))
    assert not bad.valid and "BAD_EXCEPTION" in bad.errors


def test_hex_to_bytes_strips_noise():
    assert hex_to_bytes("00 01\n02;03") == bytes([0, 1, 2, 3])
    assert hex_to_bytes("0x00") == bytes([0, 0])   # dangling nibble padded


def test_exception_table_complete():
    for code in (1, 2, 3, 4, 5, 6, 8, 10, 11):
        assert code in EXCEPTION_NAMES
