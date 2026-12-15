"""Negative gate: main.py's checks must fail when any one safeguard breaks.

Each mutant patches exactly one safeguard - even parity instead of odd,
swapped cmd/data sync, flipped Manchester convention, RT answering any
address, timeouts stripped, word count off by one, BM transmitting, or
sync not validated on decode - and re-runs the full check list.  A
mutant is CAUGHT only if at least one check FAILs; a crash is reported
separately and does not count.

    python3 tools/negative_gate.py
"""

from __future__ import annotations

import contextlib
import io
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import main  # noqa: E402
import bus1553.bus as bus_mod  # noqa: E402
import bus1553.manchester as man_mod  # noqa: E402
import bus1553.word as word_mod  # noqa: E402


@contextlib.contextmanager
def patched(target, name, value):
    original = getattr(target, name)
    setattr(target, name, value)
    try:
        yield original
    finally:
        setattr(target, name, original)


@contextlib.contextmanager
def patched_everywhere(name, value,
                       targets=(word_mod, man_mod, bus_mod, main)):
    with contextlib.ExitStack() as stack:
        for t in targets:
            if hasattr(t, name):
                stack.enter_context(patched(t, name, value))
        yield


def even_parity():
    def bad_bit(bits16):
        return 0 if sum(int(b) for b in bits16) % 2 == 0 else 1

    def bad_check(bits17):
        return sum(int(b) for b in bits17) % 2 == 0
    return patched_everywhere("parity_bit", bad_bit), \
        patched_everywhere("check_parity", bad_check)


def sync_swapped():
    real_cmd, real_data = word_mod.SYNC_CMD, word_mod.SYNC_DATA

    def swap_encode(kind, bits16):
        bits16 = [int(b) & 1 for b in bits16]
        sync = real_data if kind == "cmd" else real_cmd
        return list(sync) + word_mod.encode_bits(bits16 + [word_mod.parity_bit(bits16)])

    def swap_decode(levels):
        lv = [int(x) for x in levels]
        sync = tuple(lv[:6])
        kind = "data" if sync == real_cmd else "cmd"
        bits17 = word_mod.decode_bits(lv[6:])
        if not word_mod.check_parity(bits17):
            raise word_mod.ParityError("odd parity check failed")
        return kind, bits17[:16]

    return patched_everywhere("encode_word", swap_encode), \
        patched_everywhere("decode_word", swap_decode)


def manchester_flipped():
    def bad_enc(bit):
        return (0, 1) if bit else (1, 0)

    def bad_dec(levels):
        lv = [int(x) for x in levels]
        bits = []
        for i in range(0, len(lv), 2):
            pair = (lv[i], lv[i + 1])
            if pair == (0, 1):
                bits.append(1)
            elif pair == (1, 0):
                bits.append(0)
            else:
                raise man_mod.ManchesterError(f"invalid pair {pair}")
        return bits
    return patched_everywhere("encode_bit", bad_enc, targets=(man_mod,)), \
        patched_everywhere("decode_bits", bad_dec,
                           targets=(man_mod, word_mod, main))


def rt_answers_any_address():
    real = bus_mod.BC.run_message

    def bad(self, addr, subaddr, count, tr, payload=None):
        if not self.bus.rts:
            return real(self, addr, subaddr, count, tr, payload)
        # pretend the first registered RT is always the addressed one
        first = next(iter(self.bus.rts.values()))
        self.bus.rts[addr] = first
        return real(self, addr, subaddr, count, tr, payload)
    return patched(bus_mod.BC, "run_message", bad)


def timeouts_stripped():
    real = bus_mod.BC.run_schedule

    def bad(self, messages):
        events = real(self, messages)
        return [e for e in events if e["ev"] not in ("timeout", "fault")]
    return patched(bus_mod.BC, "run_schedule", bad)


def word_count_off_by_one():
    real = word_mod.pack_cmd

    def bad(addr, tr, subaddr, count):
        return real(addr, tr, subaddr, count - 1)
    return patched_everywhere("pack_cmd", bad)


def bm_transmits():
    real = bus_mod.BM.sniff

    def bad(self, src, levels):
        real(self, src, levels)
        kind, bits16 = word_mod.decode_word(levels)
        self.log.append(("BM", kind, bits16))
    return patched(bus_mod.BM, "sniff", bad)


def sync_not_validated():
    real = word_mod.decode_word

    def bad(levels):
        lv = [int(x) for x in levels]
        bits17 = word_mod.decode_bits(lv[6:])
        if not word_mod.check_parity(bits17):
            raise word_mod.ParityError("odd parity check failed")
        return "data", bits17[:16]
    return patched_everywhere("decode_word", bad)


MUTANTS = [
    ("M1", "even parity instead of odd", even_parity),
    ("M2", "cmd/data sync swapped", sync_swapped),
    ("M3", "Manchester convention flipped", manchester_flipped),
    ("M4", "RT answers any address", rt_answers_any_address),
    ("M5", "timeout/fault events stripped", timeouts_stripped),
    ("M6", "word count off by one", word_count_off_by_one),
    ("M7", "BM transmits onto the bus", bm_transmits),
    ("M8", "sync not validated on decode", sync_not_validated),
]


def run_mutant(make_patch):
    buffer = io.StringIO()
    try:
        patches = make_patch()
        if isinstance(patches, tuple):
            stack = contextlib.ExitStack()
            for p in patches:
                stack.enter_context(p)
            ctx = stack
        else:
            ctx = patches
        with ctx, contextlib.redirect_stdout(buffer):
            results, _metrics, _ok = main.run_checks(make_plots=False)
    except Exception as exc:  # noqa: BLE001 - a crash IS a result here
        return None, f"{type(exc).__name__}: {exc}"
    return [cid for cid, ok in results if not ok], None


def main_gate():
    print("MIL-STD-1553B bus 77 - negative gate (each mutant breaks one "
          "safeguard)")
    baseline, crash = run_mutant(contextlib.nullcontext)
    if crash or baseline:
        print(f"baseline: {'crashed: ' + crash if crash else 'FAILING '
              + ', '.join(baseline)}")
        return 1
    print("baseline: all checks pass")
    caught = 0
    for mutant_id, description, make_patch in MUTANTS:
        failed, crash = run_mutant(make_patch)
        if crash:
            print(f"  {mutant_id:<4s} {description:<36s} {'CRASHED':<11s} "
                  f"{crash}")
            continue
        verdict = "caught" if failed else "NOT CAUGHT"
        caught += bool(failed)
        print(f"  {mutant_id:<4s} {description:<36s} {verdict:<11s} "
              f"failing: {', '.join(failed) if failed else '-'}")
    print(f"\n{caught}/{len(MUTANTS)} mutants caught")
    return 0 if caught == len(MUTANTS) else 1


if __name__ == "__main__":
    sys.exit(main_gate())
