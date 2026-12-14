"""Negative gate: main.py's checks must fail when any one safeguard breaks.

Seven mutants rewrite sorter.st itself (the artifact under test) - the
debounce window, the gate confirm timeout, the jam interlock, the jam
reset, the parked-item timeout, the pattern-bit extraction, the pass
counter's edge guard - and one mutant weakens the interpreter's lexer.
Each mutant is re-run through the full check list; a mutant is CAUGHT
only if at least one check FAILs.  A crash is reported separately and
does not count.

    python3 tools/negative_gate.py
"""

from __future__ import annotations

import contextlib
import io
import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import main  # noqa: E402
import sim  # noqa: E402
import st_runtime.interpreter as interp_mod  # noqa: E402
from st_runtime import ParseError  # noqa: E402

ST_PATH = Path(__file__).resolve().parents[1] / "sorter.st"


@contextlib.contextmanager
def patched(target, name, value):
    original = getattr(target, name)
    setattr(target, name, value)
    try:
        yield original
    finally:
        setattr(target, name, original)


@contextlib.contextmanager
def source_mutant(old, new, count=None):
    """Write sorter.st with one textual mutation and point main+sim at it."""
    src = ST_PATH.read_text()
    assert src.count(old) >= 1, f"pattern not found: {old!r}"
    mutated = src.replace(old, new) if count is None else \
        src.replace(old, new, count)
    assert mutated != src
    fd, tmp = tempfile.mkstemp(suffix=".st")
    Path(tmp).write_text(mutated)
    try:
        with patched(main, "ST_PATH", Path(tmp)), \
                patched(sim, "ST_PATH", Path(tmp)):
            yield
    finally:
        Path(tmp).unlink()


def debounce_window_zeroed():
    """All four debounce calls use T#0MS: flicker passes straight through
    and the rise latency collapses - D01/D02 fail."""
    return source_mutant("T#50MS", "T#0MS")


def confirm_timeout_zeroed():
    """Gate confirm timeout T#0MS: the fault latches the cycle the
    solenoid energises - S01 (jam during a healthy divert) and J01's
    latency window fail."""
    return source_mutant("T#200MS", "T#0MS")


def interlock_removed():
    """The jam interlock no longer stops the belt - J01/J03 see
    conveyor_run stay TRUE."""
    return source_mutant("    conveyor_run := FALSE;",
                         "    conveyor_run := TRUE;")


def jam_reset_ignored():
    """The reset input is wired to FALSE: a latched jam can never be
    cleared - J02 fails."""
    return source_mutant("IF jam_reset AND gate_fault THEN",
                         "IF FALSE AND gate_fault THEN")


def parked_jam_timeout_removed():
    """Parked-item timeout raised to 60 s: no jam at 3.1 s - J03 fails."""
    return source_mutant("T#3000MS", "T#60000MS")


def pattern_bit_wrong():
    """div2 reads bit 3 instead of bit 1: pattern 7 never diverts at gate
    2 - S03's bin2 count fails."""
    return source_mutant("div2 := (gate_pattern AND 2) <> 0;",
                         "div2 := (gate_pattern AND 8) <> 0;")


def pass_counter_edge_guard_removed():
    """pass_count increments every cycle the end sensor is high instead of
    on the rising edge - N01/N02 fail."""
    return source_mutant("IF d4.out_bit AND NOT prev_s4 THEN",
                         "IF d4.out_bit THEN")


def lexer_lenient():
    """The tokenizer silently drops illegal characters instead of raising:
    C03's illegal-character source is accepted."""
    real = interp_mod.tokenize

    def lenient(src):
        try:
            return real(src)
        except ParseError:
            cleaned = re.sub(r"[^0-9A-Za-z_#():;<>=+*/. \t\n,-]", " ", src)
            return real(cleaned)

    return patched(interp_mod, "tokenize", lenient)


MUTANTS = [
    ("M1", "debounce window zeroed", debounce_window_zeroed),
    ("M2", "gate confirm timeout zeroed", confirm_timeout_zeroed),
    ("M3", "jam interlock removed", interlock_removed),
    ("M4", "jam reset ignored", jam_reset_ignored),
    ("M5", "parked-item jam timeout removed", parked_jam_timeout_removed),
    ("M6", "pattern bit extraction wrong", pattern_bit_wrong),
    ("M7", "pass counter edge guard removed", pass_counter_edge_guard_removed),
    ("M8", "lexer accepts illegal characters", lexer_lenient),
]


def run_mutant(make_patch):
    buffer = io.StringIO()
    try:
        with make_patch(), contextlib.redirect_stdout(buffer):
            results, _metrics, _ok = main.run_checks(make_plots=False)
    except Exception as exc:  # noqa: BLE001 - a crash IS a result here
        return None, f"{type(exc).__name__}: {exc}"
    return [cid for cid, ok in results if not ok], None


def main_gate():
    print("IEC 61131-3 ST conveyor sorter 91 - negative gate (each mutant "
          "breaks one safeguard)")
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
            print(f"  {mutant_id:<4s} {description:<44s} {'CRASHED':<11s} "
                  f"{crash}")
            continue
        verdict = "caught" if failed else "NOT CAUGHT"
        caught += bool(failed)
        print(f"  {mutant_id:<4s} {description:<44s} {verdict:<11s} "
              f"failing: {', '.join(failed) if failed else '-'}")
    print(f"\n{caught}/{len(MUTANTS)} mutants caught")
    return 0 if caught == len(MUTANTS) else 1


if __name__ == "__main__":
    sys.exit(main_gate())
