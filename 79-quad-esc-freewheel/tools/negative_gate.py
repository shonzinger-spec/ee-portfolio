"""Negative gate: main.py's checks must fail when any one firmware
safeguard breaks.

Each mutant rewrites one line of a COPY of firmware/esc.c (or esc.h) in
a temp dir, rebuilds the host harness, and re-runs the full check list.
A mutant is CAUGHT only if at least one check FAILs; a compile error or
crash is reported separately and does not count.

    python3 tools/negative_gate.py
"""

from __future__ import annotations

import contextlib
import io
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))

import main as drv  # noqa: E402

ESC_C = (HERE / "firmware" / "esc.c").read_text()
ESC_H = (HERE / "firmware" / "esc.h").read_text()


def mutant_src(old, new, esc_c=ESC_C, esc_h=ESC_H):
    if old in esc_c:
        return esc_c.replace(old, new), esc_h
    assert old in esc_h, f"anchor not found: {old!r}"
    return esc_c, esc_h.replace(old, new)


MUTANTS = [
    ("M1", "freewheel flag forced off",
     mutant_src("g->freewheel = (mode == ESC_BRAKE)\n"
                "                   || (mode == ESC_RUN && t >= on && g->lo[hi_phase]);",
                "g->freewheel = 0;")),
    ("M2", "dead time set to zero",
     mutant_src("#define ESC_DEAD_TICKS 4", "#define ESC_DEAD_TICKS 0")),
    ("M3", "dead time only on hi->lo edge",
     mutant_src("|| (s_lo[i] && !nl && nh))", "|| 0)")),
    ("M4", "commutation table rows swapped",
     mutant_src("    { 1, -1,  0},\n    { 1,  0, -1},",
                "    { 1,  0, -1},\n    { 1, -1,  0},")),
    ("M5", "brake drives high-sides instead of low-sides",
     mutant_src("lo_des[0] = lo_des[1] = lo_des[2] = 1;",
                "hi_des[0] = hi_des[1] = hi_des[2] = 1;")),
    ("M6", "PWM duty inverted",
     mutant_src("hi_des[hi_phase] = (t < on) ? 1 : 0;",
                "hi_des[hi_phase] = (t >= on) ? 1 : 0;")),
    ("M7", "mode ignored (always RUN)",
     mutant_src("if (mode == ESC_RUN) {", "if (1) {")),
    ("M8", "complementary low-side not driven during off-cycle",
     mutant_src("        if (t >= on)\n            lo_des[hi_phase] = 1;",
                "        if (0)\n            lo_des[hi_phase] = 1;")),
]


def run_variant(esc_c, esc_h):
    tmp = Path(tempfile.mkdtemp())
    root = tmp / "proj"
    (root / "firmware").mkdir(parents=True)
    (root / "test_host").mkdir(parents=True)
    (root / "firmware" / "esc.c").write_text(esc_c)
    (root / "firmware" / "esc.h").write_text(esc_h)
    shutil.copy(HERE / "test_host" / "host_main.c", root / "test_host")
    buffer = io.StringIO()
    try:
        with contextlib.redirect_stdout(buffer):
            results, _m, _ok = drv.run_checks(make_plots=False, workdir=tmp,
                                             src_root=root)
    except Exception as exc:  # noqa: BLE001 - compile error/crash IS a result
        return None, f"{type(exc).__name__}: {str(exc)[:80]}"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return [cid for cid, ok in results if not ok], None


def main_gate():
    print("Quad ESC freewheel 79 - negative gate (each mutant breaks one "
          "firmware safeguard)")
    baseline, crash = run_variant(ESC_C, ESC_H)
    if crash or baseline:
        print(f"baseline: {'crashed: ' + crash if crash else 'FAILING '
              + ', '.join(baseline)}")
        return 1
    print("baseline: all checks pass")
    caught = 0
    for mutant_id, description, (esc_c, esc_h) in MUTANTS:
        failed, crash = run_variant(esc_c, esc_h)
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
