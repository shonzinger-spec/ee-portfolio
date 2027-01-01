#!/usr/bin/env python3
"""Run random programs on the RTL and on a one-instruction-at-a-time model, and compare.

Usage: random_programs.py COMPILED_TESTBENCH
"""
import random
import subprocess
import sys
import tempfile

PROGRAMS, LIMIT = 1000, 800


def model(program):
    """Return registers, memory and expected clock counts at HALT, or None if it runs too long."""
    regs, memory, pc = [0] * 8, [(i * 7 + 3) & 255 for i in range(256)], 0
    steps = stalls = taken = 0
    loaded = 0  # register written by a load in the previous instruction
    while steps < LIMIT:
        word = program[pc]
        op, a, b, c = word >> 12, word >> 9 & 7, word >> 6 & 7, word >> 3 & 7
        offset = (word & 63) - (64 if word & 32 else 0)
        pc, steps, value = (pc + 1) & 255, steps + 1, None
        sources = {1: (b, c), 2: (b, c), 3: (b, c), 4: (b, c), 5: (b, c), 6: (b,), 7: (b,), 8: (a, b), 9: (a, b)}.get(op, ())
        stalls += loaded != 0 and loaded in sources
        loaded = a if op == 7 else 0
        if op == 1:
            value = regs[b] + regs[c]
        elif op == 2:
            value = regs[b] - regs[c]
        elif op == 3:
            value = regs[b] & regs[c]
        elif op == 4:
            value = regs[b] | regs[c]
        elif op == 5:
            value = regs[b] ^ regs[c]
        elif op == 6:
            value = regs[b] + offset
        elif op == 7:
            value = memory[(regs[b] + offset) & 255]
        elif op == 8:
            memory[(regs[b] + offset) & 255] = regs[a]
        elif op == 9 and regs[a] == regs[b]:
            pc, taken = (pc + offset) & 255, taken + 1
        elif op == 15:
            # One clock per instruction, four to drain, one per stall, two per taken branch.
            return [1, steps + 4 + stalls + 2 * taken, stalls, taken] + regs + memory
        if value is not None and a:
            regs[a] = value & 255
    return None


def random_program(rng):
    words = []
    for _ in range(256):
        op = 15 if rng.random() < 0.01 else rng.choice((0, 1, 2, 3, 4, 5, 6, 6, 7, 7, 7, 8, 8, 9, 9, 10, 11, 12, 13, 14))
        few = rng.random() < 0.7  # few registers, so that instructions depend on each other
        word = op << 12 | rng.randrange(4 if few else 8) << 9 | rng.randrange(4 if few else 8) << 6
        word |= rng.randrange(4 if few else 8) << 3 if op < 6 else rng.randrange(64)
        words.append(word)
    return words


def main():
    rng, programs, expected = random.Random(42), [], []
    while len(programs) < PROGRAMS:
        program = random_program(rng)
        result = model(program)
        if result:
            programs.append(program)
            expected.append(result)
    with tempfile.NamedTemporaryFile("w", suffix=".hex") as file:
        file.write("\n".join(f"{word:04x}" for program in programs for word in program) + "\n")
        file.flush()
        output = subprocess.run(["vvp", sys.argv[1], f"+programs={file.name}", f"+count={PROGRAMS}"],
                                capture_output=True, text=True, check=True).stdout
    actual = [list(map(int, line.split()[1:])) for line in output.splitlines() if line.startswith("RESULT") and "x" not in line]
    if len(actual) != PROGRAMS:
        sys.exit(f"FAILED: {len(actual)} of {PROGRAMS} results")
    wrong = [i for i in range(PROGRAMS) if actual[i] != expected[i]]
    if wrong:
        i = wrong[0]
        sys.exit(f"FAILED: {len(wrong)} of {PROGRAMS} programs differ; program {i}: got {actual[i][:12]}, expected {expected[i][:12]}")
    print(f"PASS: {PROGRAMS} random programs match the model in registers, memory, clocks, stalls and branches "
          f"({sum(e[2] for e in expected)} stalls, {sum(e[3] for e in expected)} taken branches)")


if __name__ == "__main__":
    main()
