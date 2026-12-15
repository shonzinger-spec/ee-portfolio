#!/usr/bin/env python3
"""Independent directed checks for the reference vectors used by the RTL tables."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import gen_tables as codec


def check(data, ctrl, rd, expected_code, expected_rd):
    got = codec.encode(data, ctrl, rd)
    assert got == (int(expected_code, 2), expected_rd), (data, ctrl, rd, got, expected_code, expected_rd)


def main():
    # D.0.0 examples, K28.5 comma pair, and K29.7 from the published table.
    check(0x00, 0, 0, "1001110100", 0)
    check(0x00, 0, 1, "0110001011", 1)
    check(0xbc, 1, 0, "0011111010", 1)
    check(0xbc, 1, 1, "1100000101", 0)
    check(0xfd, 1, 1, "0100010111", 1)

    # All 12 K characters on each incoming RD match the published wire table.
    expected_neg = ["0011110100", "0011111001", "0011110101", "0011110011",
                    "0011110010", "0011111010", "0011110110", "0011111000",
                    "1110101000", "1101101000", "1011101000", "0111101000"]
    expected_pos = ["1100001011", "1100000110", "1100001010", "1100001100",
                    "1100001101", "1100000101", "1100001001", "1100000111",
                    "0001010111", "0010010111", "0100010111", "1000010111"]
    symbols = [0x1c + (y << 5) for y in range(8)] + [0xf7, 0xfb, 0xfd, 0xfe]
    neg_next = [0, 1, 1, 1, 0, 1, 1, 0, 0, 0, 0, 0]
    pos_next = [1, 0, 0, 0, 1, 0, 0, 1, 1, 1, 1, 1]
    for value, neg, pos, next_neg, next_pos in zip(symbols, expected_neg, expected_pos, neg_next, pos_next):
        check(value, 1, 0, neg, next_neg)
        check(value, 1, 1, pos, next_pos)
    print("PASS: 29 published 8b/10b reference vectors")


if __name__ == "__main__":
    main()
