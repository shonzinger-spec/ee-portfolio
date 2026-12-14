"""Modbus/TCP frame parsing and validation.

Frame layout (MODBUS Messaging on TCP/IP Implementation Guide v1.0b):

    MBAP header (7 bytes):
        bytes 0-1  transaction identifier (TID, echoed by the response)
        bytes 2-3  protocol identifier (0 for Modbus)
        bytes 4-5  length = number of following bytes (unit ID + PDU)
        byte  6    unit identifier
    PDU:
        byte  7    function code (response exception: fc | 0x80)
        bytes 8..  per-function data

Validation rules implemented per function code (request and response
forms), all with machine-readable error codes so the monitor can
categorise anomalies instead of just "bad":

    BAD_PROTOCOL_ID   bytes 2-3 != 0
    BAD_LENGTH        length field != 1 + actual PDU byte count
    TRUNCATED         fewer bytes than the MBAP length field promises
    BAD_FUNCTION_CODE function code not in the supported set
    BAD_FC_DATA       per-function data constraints violated (counts,
                      reserved values, byte-count fields)
    BAD_EXCEPTION     exception frame with an unknown exception code
    RESYNC_SKIP       garbage bytes skipped before a resynchronised frame
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

import numpy as np

FUNCTION_NAMES = {
    1: "read coils",
    2: "read discrete inputs",
    3: "read holding registers",
    4: "read input registers",
    5: "write single coil",
    6: "write single register",
    15: "write multiple coils",
    16: "write multiple registers",
}

EXCEPTION_NAMES = {
    1: "illegal function",
    2: "illegal data address",
    3: "illegal data value",
    4: "slave device failure",
    5: "acknowledge",
    6: "slave device busy",
    8: "memory parity error",
    10: "gateway path unavailable",
    11: "gateway target failed",
}

ERROR_NAMES = {
    "BAD_PROTOCOL_ID": "protocol identifier is not 0",
    "BAD_LENGTH": "length field does not match the frame",
    "TRUNCATED": "frame shorter than its length field",
    "BAD_FUNCTION_CODE": "unsupported function code",
    "BAD_FC_DATA": "function-code data constraints violated",
    "BAD_EXCEPTION": "unknown exception code",
    "RESYNC_SKIP": "garbage skipped before resynchronisation",
}

# per-FC request data-length constraints and register/coil count bounds:
# fc -> (request data length or None, min count, max count, is_write)
_FC_RULES = {
    1: (4, 1, 2000, False),
    2: (4, 1, 2000, False),
    3: (4, 1, 125, False),
    4: (4, 1, 125, False),
    5: (4, 1, 1, True),
    6: (4, 1, 1, True),
    15: (None, 1, 1968, True),     # length depends on the byte count
    16: (None, 1, 123, True),
}

_HEX_CLEAN = re.compile(r"[^0-9a-fA-F]")


def hex_to_bytes(hex_stream: str) -> bytes:
    """Hex character stream -> bytes (whitespace/newlines/punctuation ignored)."""
    clean = _HEX_CLEAN.sub("", hex_stream)
    if len(clean) % 2 == 1:
        clean += "0"               # dangling nibble: pad, flagged upstream
    return bytes.fromhex(clean)


@dataclass
class ParsedFrame:
    """One parsed frame with its validation verdicts."""

    raw: bytes                     # exact bytes consumed (after resync skip)
    skipped: int                   # garbage bytes skipped before this frame
    valid: bool
    errors: list = field(default_factory=list)   # list of error-code strings
    tid: int | None = None
    protocol_id: int | None = None
    length_field: int | None = None
    unit_id: int | None = None
    function_code: int | None = None
    is_exception: bool = False
    exception_code: int | None = None
    direction: str = "?"           # "request" | "response" | "exception"
    quantity: int | None = None    # register/coil count when applicable
    register_values: tuple = ()    # payload values (responses)

    def error_summary(self) -> str:
        return ",".join(self.errors) if self.errors else "ok"


def _check_fc_data(fc: int, data: bytes, is_response: bool) -> list:
    """Per-function-code constraint checks; returns error-code strings."""
    errs = []
    if fc not in _FC_RULES:
        return ["BAD_FUNCTION_CODE"]
    _, lo, hi, _is_write = _FC_RULES[fc]
    if is_response:
        if fc in (1, 2, 3, 4):
            if len(data) < 1:
                return ["BAD_FC_DATA"]
            bc = data[0]
            if bc != len(data) - 1:
                errs.append("BAD_FC_DATA")
        elif fc in (5, 6):
            if len(data) != 4:
                errs.append("BAD_FC_DATA")
            if fc == 5 and len(data) == 4 \
                    and data[2:4] not in (b"\x00\x00", b"\xff\x00"):
                errs.append("BAD_FC_DATA")
        elif fc in (15, 16):
            if len(data) != 4:
                errs.append("BAD_FC_DATA")
        return errs

    if fc in (1, 2, 3, 4):
        if len(data) != 4:
            return ["BAD_FC_DATA"]
        qty = int.from_bytes(data[2:4], "big")
        if not lo <= qty <= hi:
            errs.append("BAD_FC_DATA")
    elif fc == 5:
        if len(data) != 4:
            return ["BAD_FC_DATA"]
        if data[2:4] not in (b"\x00\x00", b"\xff\x00"):
            errs.append("BAD_FC_DATA")     # 0x0000 / 0xFF00 are the only coil states
    elif fc == 6:
        if len(data) != 4:
            return ["BAD_FC_DATA"]
    elif fc == 15:
        if len(data) < 5:
            return ["BAD_FC_DATA"]
        qty = int.from_bytes(data[2:4], "big")
        bc = data[4]
        if not 1 <= qty <= hi or bc != math_ceil(qty / 8) or bc != len(data) - 5:
            errs.append("BAD_FC_DATA")
    elif fc == 16:
        if len(data) < 5:
            return ["BAD_FC_DATA"]
        qty = int.from_bytes(data[2:4], "big")
        bc = data[4]
        if not 1 <= qty <= hi or bc != 2 * qty or bc != len(data) - 5:
            errs.append("BAD_FC_DATA")
    return errs


def math_ceil(x):
    return int(-(-x // 1))


def parse_frame(raw: bytes, skipped: int = 0) -> ParsedFrame:
    """Parse one candidate frame from raw bytes (starting at the MBAP)."""
    pf = ParsedFrame(raw=raw, skipped=skipped, valid=True)
    if len(raw) < 8:
        pf.valid = False
        pf.errors.append("TRUNCATED")
        return pf
    pf.tid = int.from_bytes(raw[0:2], "big")
    pf.protocol_id = int.from_bytes(raw[2:4], "big")
    pf.length_field = int.from_bytes(raw[4:6], "big")
    pf.unit_id = raw[6]
    if pf.protocol_id != 0:
        pf.valid = False
        pf.errors.append("BAD_PROTOCOL_ID")

    pdu_len = pf.length_field - 1
    if pf.length_field < 2:
        pf.valid = False
        pf.errors.append("BAD_LENGTH")
        return pf
    if 7 + pdu_len > len(raw):
        pf.valid = False
        pf.errors.append("TRUNCATED")
        return pf
    body = raw[7:7 + pdu_len]
    if 7 + pdu_len != len(raw):
        pf.valid = False
        pf.errors.append("BAD_LENGTH")     # trailing bytes beyond the PDU

    if not body:
        pf.valid = False
        pf.errors.append("TRUNCATED")
        return pf
    fc = body[0]
    if fc & 0x80:
        pf.is_exception = True
        pf.function_code = fc & 0x7F
        pf.direction = "exception"
        if len(body) != 2 or body[1] not in EXCEPTION_NAMES:
            pf.valid = False
            pf.errors.append("BAD_EXCEPTION")
        else:
            pf.exception_code = body[1]
        return pf

    pf.function_code = fc
    data = body[1:]
    if fc not in FUNCTION_NAMES:
        pf.valid = False
        pf.errors.append("BAD_FUNCTION_CODE")
        return pf
    pf.direction = _guess_direction(fc, data)
    is_response = pf.direction == "response"
    fc_errs = _check_fc_data(fc, data, is_response=is_response)
    if fc_errs:
        pf.valid = False
        pf.errors.extend(fc_errs)
    if fc in (1, 2, 3, 4):
        if is_response:
            vals = data[1:]
            if fc in (3, 4):
                pf.quantity = len(vals) // 2
                pf.register_values = tuple(
                    int.from_bytes(vals[i:i + 2], "big")
                    for i in range(0, len(vals) - len(vals) % 2, 2))
            else:
                pf.quantity = len(vals) * 8
        elif len(data) == 4:
            pf.quantity = int.from_bytes(data[2:4], "big")
    elif fc in (15, 16) and len(data) >= 5 and not is_response:
        pf.quantity = int.from_bytes(data[2:4], "big")
    return pf


def _guess_direction(fc: int, data: bytes) -> str:
    """Requests and responses share function codes; the frame shape
    disambiguates: read requests carry exactly 4 data bytes (start +
    quantity), read responses carry a byte count + payload (never 4 for
    the quantities this monitor sees, since qty >= 1 means >= 3 bytes...
    a qty-1 read response is 3 bytes, a qty-0 illegal request is 4);
    FC15/16 responses are the 4-byte address+quantity echo."""
    if fc in (1, 2, 3, 4):
        if len(data) >= 1 and data[0] == len(data) - 1 and len(data) != 4:
            return "response"
        return "request"
    if fc in (15, 16):
        return "response" if len(data) == 4 else "request"
    return "request"                                  # 5/6 echo: contextual


def parse_stream(data: bytes):
    """Parse a byte stream back-to-back; resynchronise on garbage.

    The stream is a sequence of MBAP frames. When the bytes do not parse
    into a frame consistent with its own MBAP length field, the parser
    skips one byte and retries from there - the standard behaviour for a
    monitor that joins a stream mid-flight.

    A skipped-to candidate is only RE-LOCKED onto when it is structurally
    Modbus: at least 8 bytes, protocol id 0, a self-consistent length
    field, and a supported function code (or a well-formed exception).
    Without this rule a garbage byte pair that mimics a small length
    field would swallow whole real frames behind it.  Content-level
    faults (illegal quantities, bad coil states, unknown exception codes)
    are still accepted - they are real frames carrying bad data, which is
    precisely what a monitor must report.
    """
    frames = []
    pos = 0
    skipped_total = 0
    skipped_here = 0
    n = len(data)
    while pos < n:
        if n - pos < 8:
            skipped_total += n - pos
            break
        candidate_len = int.from_bytes(data[pos + 4:pos + 6], "big") \
            if n - pos >= 6 else 0
        total = 6 + candidate_len if candidate_len >= 2 else 0
        plausible = False
        if total >= 8 and pos + total <= n:
            pf = parse_frame(data[pos:pos + total], skipped=skipped_here)
            structural = set(pf.errors) & {"BAD_LENGTH", "TRUNCATED"}
            shaped = (pf.function_code in FUNCTION_NAMES
                      or (pf.is_exception and len(pf.raw) >= 9))
            plausible = (pf.protocol_id == 0 and not structural and shaped)
        if not plausible:
            skipped_here += 1
            skipped_total += 1
            pos += 1
            continue
        frames.append(pf)
        skipped_here = 0
        pos += total
    return frames, skipped_total
