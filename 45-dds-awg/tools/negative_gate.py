"""Negative gate: main.py's checks must fail when any one safeguard in
rtl/dds.v breaks.

Each mutant string-replaces exactly one line of a temp copy of dds.v
(truncation shift wrong, accumulator not incremented, FTW replaced by 1,
sine ROM replaced by triangle, LSB phase bits, reset to all-ones, LUT
amplitude halved, output offset) and re-runs the full check list against
the rebuilt sim.  A mutant is CAUGHT only if at least one check FAILs; a
compile error or crash is reported separately and does not count.

    python3 tools/negative_gate.py
"""

from __future__ import annotations

import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import main  # noqa: E402

RTL = (Path(__file__).resolve().parents[1] / "rtl" / "dds.v").read_text()

MUTANTS = [
    ("M1", "phase truncation shift wrong (bit 30 down)",
     "sample <= $signed(rom[acc[PHASE-1 -: PB]]);",
     "sample <= $signed(rom[acc[PHASE-2 -: PB]]);"),
    ("M2", "accumulator not incremented",
     "acc    <= acc + ftw;",
     "acc    <= acc;"),
    ("M3", "FTW ignored (fixed +1 step)",
     "acc    <= acc + ftw;",
     "acc    <= acc + 32'd1;"),
    ("M4", "sine ROM replaced by triangle",
     "rom[i] = $sin(2.0 * 3.14159265358979 * i / N) * ((1 << (OUT_W-1)) - 1);",
     "rom[i] = (i < N/2 ? 2*i : 2*(N-i)) * ((1 << (OUT_W-1)) - 1) / (N/2);"),
    ("M5", "phase index = LSBs instead of MSBs",
     "sample <= $signed(rom[acc[PHASE-1 -: PB]]);",
     "sample <= $signed(rom[acc[0 +: PB]]);"),
    ("M6", "reset to all-ones (phase offset)",
     "acc    <= {PHASE{1'b0}};",
     "acc    <= {PHASE{1'b1}};"),
    ("M7", "LUT amplitude halved",
     "* ((1 << (OUT_W-1)) - 1);",
     "* ((1 << (OUT_W-2)) - 1);"),
    ("M8", "output offset by +4 LSB",
     "sample <= $signed(rom[acc[PHASE-1 -: PB]]);",
     "sample <= $signed(rom[acc[PHASE-1 -: PB]]) + 4;"),
]


def run_with_rtl(rtl_text: str):
    tmp = Path(tempfile.mkdtemp(prefix="dds45_mut_"))
    try:
        (tmp / "dds.v").write_text(rtl_text)
        results, _metrics, _ok = main.run_checks(make_plots=False,
                                                rtl_dir=tmp)
        return [cid for cid, ok in results if not ok], None
    except Exception as exc:  # noqa: BLE001 - a crash IS a result here
        return None, f"{type(exc).__name__}: {exc}"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main_gate():
    print("DDS AWG 45 - negative gate (each mutant breaks one line of "
          "rtl/dds.v)")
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
