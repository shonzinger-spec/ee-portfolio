"""Negative gate: main.py's checks must fail when any one safeguard in
rtl/line_buffer.v breaks.

Each mutant string-replaces exactly one line of a temp copy of
line_buffer.v (window tap off by one, cascade broken, row 2 not delayed,
valid row threshold wrong, column check dropped, input ignored, window
rows swapped, column counter broken) and re-runs the full check list
against the rebuilt sim.  A mutant is CAUGHT only if at least one check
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

RTL = (Path(__file__).resolve().parents[1] / "rtl" / "line_buffer.v").read_text()

MUTANTS = [
    ("M1", "window tap off by one (lb0[2..0] -> [3..1])",
     "lb0[2], lb0[1], lb0[0]};",
     "lb0[3], lb0[2], lb0[1]};"),
    ("M2", "lb1 cascade broken (fed from din)",
     "lb1[0] <= lb0[IMG_W-1];",
     "lb1[0] <= din;"),
    ("M3", "lb2 not cascaded (stuck at 0)",
     "lb2[0] <= lb1[IMG_W-1];",
     "lb2[0] <= {PIX_W{1'b0}};"),
    ("M4", "valid row threshold wrong (IMG_W+2)",
     "valid_r <= (count >= 2*IMG_W + 2) && (col >= 2);",
     "valid_r <= (count >= IMG_W + 2) && (col >= 2);"),
    ("M5", "column-valid check dropped",
     "valid_r <= (count >= 2*IMG_W + 2) && (col >= 2);",
     "valid_r <= (count >= 2*IMG_W + 2);"),
    ("M6", "input pixel ignored",
     "lb0[0] <= din;",
     "lb0[0] <= lb0[0];"),
    ("M7", "window rows swapped (lb2 <-> lb0)",
     "assign window = {lb2[2], lb2[1], lb2[0],",
     "assign window = {lb0[2], lb0[1], lb0[0],"),
    ("M8", "column counter stuck at 0",
     "if (col == IMG_W - 1) col <= 0;\n            else col <= col + 1;",
     "col <= 0;"),
]


def run_with_rtl(rtl_text: str):
    tmp = Path(tempfile.mkdtemp(prefix="lb47_mut_"))
    try:
        (tmp / "line_buffer.v").write_text(rtl_text)
        results, _metrics, _ok = main.run_checks(make_plots=False,
                                                rtl_dir=tmp)
        return [cid for cid, ok in results if not ok], None
    except Exception as exc:  # noqa: BLE001 - a crash IS a result here
        return None, f"{type(exc).__name__}: {exc}"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main_gate():
    print("CNN line buffer 47 - negative gate (each mutant breaks one "
          "line of rtl/line_buffer.v)")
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
