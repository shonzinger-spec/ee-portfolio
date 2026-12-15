"""1553B-style 20-bit-time words on the Manchester wire.

Wire format: 6 half-bits of sync (3 bit-times at one level, violating
Manchester on purpose) + 17 Manchester bits (16 info bits + 1 odd parity
bit over the 16) = 40 half-bits = 20 bit-times at 1 Mbps.

Command/status sync is high-then-low; data sync is low-then-high.

Command word layout (16 info bits): [RT addr 5][T/R 1][subaddr 5]
[word count 5].
"""

from __future__ import annotations

from .manchester import ManchesterError, decode_bits, encode_bits

SYNC_CMD = (1, 1, 1, 0, 0, 0)
SYNC_DATA = (0, 0, 0, 1, 1, 1)

WORD_HALF_BITS = 40          # 20 bit-times


class SyncError(ValueError):
    pass


class ParityError(ValueError):
    pass


def parity_bit(bits16) -> int:
    """Odd parity over the 16 info bits: total ones (incl. parity) odd."""
    return 1 if sum(int(b) for b in bits16) % 2 == 0 else 0


def check_parity(bits17) -> bool:
    return sum(int(b) for b in bits17) % 2 == 1


def pack_cmd(addr: int, tr: int, subaddr: int, count: int) -> list:
    bits = [0] * 16
    for i in range(5):
        bits[i] = (addr >> (4 - i)) & 1
    bits[5] = tr & 1
    for i in range(5):
        bits[6 + i] = (subaddr >> (4 - i)) & 1
    for i in range(5):
        bits[11 + i] = (count >> (4 - i)) & 1
    return bits


def unpack_cmd(bits16) -> dict:
    v = int("".join(str(b) for b in bits16), 2)
    return {"addr": (v >> 11) & 0x1F, "tr": (v >> 10) & 1,
            "subaddr": (v >> 5) & 0x1F, "count": v & 0x1F}


def encode_word(kind: str, bits16) -> list:
    """kind: 'cmd' or 'data'.  Returns 40 half-bit levels."""
    bits16 = [int(b) & 1 for b in bits16]
    assert len(bits16) == 16
    sync = SYNC_CMD if kind == "cmd" else SYNC_DATA
    return list(sync) + encode_bits(bits16 + [parity_bit(bits16)])


def decode_word(levels) -> tuple:
    """(kind, bits16) from 40 half-bit levels.  Raises SyncError,
    ManchesterError or ParityError."""
    lv = [int(x) for x in levels]
    if len(lv) != WORD_HALF_BITS:
        raise SyncError(f"word must be {WORD_HALF_BITS} half-bits")
    sync = tuple(lv[:6])
    if sync == SYNC_CMD:
        kind = "cmd"
    elif sync == SYNC_DATA:
        kind = "data"
    else:
        raise SyncError(f"bad sync {sync}")
    bits17 = decode_bits(lv[6:])
    if not check_parity(bits17):
        raise ParityError("odd parity check failed")
    return kind, bits17[:16]
