"""Negative gate: main.py's checks must fail when any one safeguard in
rtl/lfsr.v breaks.

Each mutant string-replaces exactly one line of a temp copy of lfsr.v
(wrong tap, dropped tap, inverted feedback, reversed shift, zero reset,
LSB output, ignored load) and re-runs the full check list against the
rebuilt simulation.  A mutant is CAUGHT only if at least one check
FAILs; a compile error or crash is reported separately and does not
count.

    python3 tools/negative_gate.py
"""

from __future__ import annotations

import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import main  # noqa: E402

RTL = (Path(__file__).resolve().parents[1] / "rtl" / "lfsr.v").read_text()

MUTANTS = [
    ("M1", "16-bit tap wrong (s[10]->s[9])",
     "16:      fb = s[15] ^ s[13] ^ s[12] ^ s[10];",
     "16:      fb = s[15] ^ s[13] ^ s[12] ^ s[9];"),
    ("M2", "32-bit tap dropped",
     "32:      fb = s[31] ^ s[21] ^ s[1]  ^ s[0];",
     "32:      fb = s[31] ^ s[21] ^ s[1];"),
    ("M3", "64-bit tap dropped (locks at all-ones)",
     "64:      fb = s[63] ^ s[62] ^ s[60] ^ s[59];",
     "64:      fb = s[63] ^ s[62] ^ s[60];"),
    ("M4", "feedback inverted (16-bit)",
     "16:      fb = s[15] ^ s[13] ^ s[12] ^ s[10];",
     "16:      fb = ~(s[15] ^ s[13] ^ s[12] ^ s[10]);"),
    ("M5", "shift direction reversed",
     "else           r <= {r[WIDTH-2:0], fb(r)};",
     "else           r <= {fb(r), r[WIDTH-1:1]};"),
    ("M6", "load seed off by one",
     "else if (load) r <= seed;",
     "else if (load) r <= seed ^ {{(WIDTH-1){1'b0}}, 1'b1};"),
    ("M7", "output bit = LSB instead of MSB",
     "assign bit_out = r[WIDTH-1];",
     "assign bit_out = r[0];"),
    ("M8", "load ignored (seed never applied)",
     "else if (load) r <= seed;",
     "else if (load) r <= r;"),
]


def run_with_rtl(rtl_text: str):
    tmp = Path(tempfile.mkdtemp(prefix="lfsr49_mut_"))
    try:
        (tmp / "lfsr.v").write_text(rtl_text)
        results, _metrics, _ok = main.run_checks(make_plots=False,
                                                rtl_dir=tmp)
        return [cid for cid, ok in results if not ok], None
    except Exception as exc:  # noqa: BLE001 - a crash IS a result here
        return None, f"{type(exc).__name__}: {exc}"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main_gate():
    print("LFSR BIST 49 - negative gate (each mutant breaks one line of "
          "rtl/lfsr.v)")
    baseline, crash = run_with_rtl(RTL)
    if crash or baseline:
        print(f"baseline: {'crashed: ' + crash if crash else 'FAILING '
              + ', '.join(baseline)}")
        return 1
    print("baseline: all checks pass")
    caught = 0
    for mutant_id, description, old, new in MUTANTS:
        assert RTL.count(old) == 1, f"pattern not unique: {old}"
        failed, crash = run_with_rtl(RTL.replace(old, new))
        if crash:
            print(f"  {mutant_id:<4s} {description:<40s} {'CRASHED':<11s} "
                  f"{crash}")
            continue
        verdict = "caught" if failed else "NOT CAUGHT"
        caught += bool(failed)
        print(f"  {mutant_id:<4s} {description:<40s} {verdict:<11s} "
              f"failing: {', '.join(failed) if failed else '-'}")
    print(f"\n{caught}/{len(MUTANTS)} mutants caught")
    return 0 if caught == len(MUTANTS) else 1


if __name__ == "__main__":
    sys.exit(main_gate())
