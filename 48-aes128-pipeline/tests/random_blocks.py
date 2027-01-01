#!/usr/bin/env python3
"""Compare the RTL with a separate AES-128 written from FIPS 197.

Usage: random_blocks.py COMPILED_TESTBENCH
The reference calculates its S-box instead of using a table, and is itself
checked against the worked example in FIPS 197 first.
"""
import random
import subprocess
import sys
import tempfile

BLOCKS = 2000


def multiply(a, b):
    product = 0
    while b:
        product ^= a if b & 1 else 0
        a = (a << 1) ^ (0x11B if a & 0x80 else 0)
        b >>= 1
    return product


def sbox_entry(value):
    inverse = next((x for x in range(256) if multiply(value, x) == 1), 0)
    result = 0x63
    for turn in range(5):
        result ^= ((inverse << turn) | (inverse >> (8 - turn))) & 0xFF
    return result


SBOX = [sbox_entry(value) for value in range(256)]


def encrypt(key, block):
    words = [list(key[i:i + 4]) for i in range(0, 16, 4)]
    constant = 1
    for i in range(4, 44):
        word = list(words[-1])
        if i % 4 == 0:
            word = [SBOX[b] for b in word[1:] + word[:1]]
            word[0] ^= constant
            constant = multiply(constant, 2)
        words.append([a ^ b for a, b in zip(words[i - 4], word)])
    round_keys = [sum(words[i:i + 4], []) for i in range(0, 44, 4)]
    state = [a ^ b for a, b in zip(block, round_keys[0])]
    for number in range(1, 11):
        state = [SBOX[b] for b in state]
        state = [state[(i + 4 * (i % 4)) % 16] for i in range(16)]
        if number < 10:
            mixed = []
            for c in range(0, 16, 4):
                column = state[c:c + 4]
                mixed += [multiply(column[r], 2) ^ multiply(column[(r + 1) % 4], 3) ^ column[(r + 2) % 4] ^ column[(r + 3) % 4]
                          for r in range(4)]
            state = mixed
        state = [a ^ b for a, b in zip(state, round_keys[number])]
    return bytes(state)


def main():
    if encrypt(bytes(range(16)), bytes.fromhex("00112233445566778899aabbccddeeff")).hex() != "69c4e0d86a7b0430d8cdb78070b4c55a":
        sys.exit("FAILED: the reference itself is wrong")
    rng = random.Random(197)
    inputs = [(rng.randbytes(16), rng.randbytes(16)) for _ in range(BLOCKS)]
    inputs[:4] = [(bytes(16), bytes(16)), (b"\xff" * 16, b"\xff" * 16), (bytes(16), b"\xff" * 16), (b"\xff" * 16, bytes(16))]
    with tempfile.NamedTemporaryFile("w", suffix=".hex") as file:
        file.write("\n".join((key + block).hex() for key, block in inputs) + "\n")
        file.flush()
        run = subprocess.run(["vvp", "-n", sys.argv[1], f"+inputs={file.name}", f"+count={BLOCKS}"], capture_output=True, text=True)
    if run.returncode:
        sys.exit("FAILED: " + run.stdout[-300:] + run.stderr)
    results = [line.split()[1] for line in run.stdout.splitlines() if line.startswith("RESULT")]
    if len(results) != BLOCKS:
        sys.exit(f"FAILED: {len(results)} results for {BLOCKS} blocks")
    wrong = [i for i, (pair, result) in enumerate(zip(inputs, results)) if encrypt(*pair).hex() != result]
    if wrong:
        sys.exit(f"FAILED: {len(wrong)} of {BLOCKS} blocks are wrong, first at {wrong[0]}")
    print(f"PASS: {BLOCKS} random keys and blocks match the reference, with gaps, exact latency and a reset")


if __name__ == "__main__":
    main()
