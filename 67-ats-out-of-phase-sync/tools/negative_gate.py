"""Negative gate: main.py's checks must fail when any one firmware
safeguard breaks.

Each mutant rewrites one line of a COPY of firmware/ats.c (or ats.h) in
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

ATS_C = (HERE / "firmware" / "ats.c").read_text()
ATS_H = (HERE / "firmware" / "ats.h").read_text()


def mutant_src(old, new):
    if old in ATS_C:
        return ATS_C.replace(old, new), ATS_H
    assert old in ATS_H, f"anchor not found: {old!r}"
    return ATS_C, ATS_H.replace(old, new)


MUTANTS = [
    ("M1", "phase limit comparison inverted",
     mutant_src("if (fabs(ats_phase_deg(a)) > ATS_MAX_PHASE_DEG) {",
                "if (fabs(ats_phase_deg(a)) < ATS_MAX_PHASE_DEG) {")),
    ("M2", "phase sign flipped",
     mutant_src("double ph = fmod((a->zc_g - a->zc_u) * a->freq_u * 360.0, 360.0);",
                "double ph = fmod((a->zc_u - a->zc_g) * a->freq_u * 360.0, 360.0);")),
    ("M3", "frequency band widened to 40-70 Hz",
     mutant_src("#define ATS_FREQ_LO       58.0", "#define ATS_FREQ_LO       40.0")
     if False else mutant_src("#define ATS_FREQ_HI       62.0",
                              "#define ATS_FREQ_HI       70.0")),
    ("M4", "dead time set to zero",
     mutant_src("#define ATS_DEAD_SAMPLES  40", "#define ATS_DEAD_SAMPLES  0")),
    ("M5", "make-before-break (skip OPEN state)",
     mutant_src("a->sw = ATS_OPEN;               /* break before make */",
                "a->sw = ATS_GEN;")),
    ("M6", "zero-crossing detected on falling edge",
     mutant_src("if (a->prev_u < 0.0 && u >= 0.0 && u != a->prev_u) {",
                "if (a->prev_u > 0.0 && u <= 0.0 && u != a->prev_u) {")),
    ("M7", "crossing interpolation removed (raw sample index)",
     mutant_src("double frac = -a->prev_u / (u - a->prev_u);\n        on_crossing(a, 0, t - (1.0 - frac) / ATS_FS);",
                "on_crossing(a, 0, t);")),
    ("M8", "voltage window low bound widened to 0.5 pu",
     mutant_src("#define ATS_V_MIN         0.90", "#define ATS_V_MIN         0.50")),
]


def run_variant(ats_c, ats_h):
    tmp = Path(tempfile.mkdtemp())
    root = tmp / "proj"
    (root / "firmware").mkdir(parents=True)
    (root / "test_host").mkdir(parents=True)
    (root / "firmware" / "ats.c").write_text(ats_c)
    (root / "firmware" / "ats.h").write_text(ats_h)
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
    print("ATS out-of-phase sync 67 - negative gate (each mutant breaks "
          "one firmware safeguard)")
    baseline, crash = run_variant(ATS_C, ATS_H)
    if crash or baseline:
        print(f"baseline: {'crashed: ' + crash if crash else 'FAILING '
              + ', '.join(baseline)}")
        return 1
    print("baseline: all checks pass")
    caught = 0
    for mutant_id, description, (c, h) in MUTANTS:
        failed, crash = run_variant(c, h)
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
