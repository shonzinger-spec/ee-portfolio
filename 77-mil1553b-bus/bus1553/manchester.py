"""Manchester II bi-phase encoding (1553B convention).

Levels are half-bit samples: 1 = high (+), 0 = low (-).
Bit 1 encodes as high-to-low (1,0); bit 0 as low-to-high (0,1).
A pair that is not one of those two is a Manchester violation.
"""

from __future__ import annotations


class ManchesterError(ValueError):
    """A half-bit pair is not a valid Manchester bit."""


def encode_bit(bit: int) -> tuple:
    return (1, 0) if bit else (0, 1)


def encode_bits(bits) -> list:
    out = []
    for b in bits:
        out.extend(encode_bit(int(b)))
    return out


def decode_bits(levels) -> list:
    """Decode half-bit levels back to bits; raise ManchesterError on a
    non-Manchester pair."""
    lv = [int(x) for x in levels]
    if len(lv) % 2:
        raise ManchesterError("odd number of half-bits")
    bits = []
    for i in range(0, len(lv), 2):
        pair = (lv[i], lv[i + 1])
        if pair == (1, 0):
            bits.append(1)
        elif pair == (0, 1):
            bits.append(0)
        else:
            raise ManchesterError(f"invalid half-bit pair {pair}")
    return bits
