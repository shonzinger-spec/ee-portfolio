"""Negative gate: main.py's checks must fail when any one safeguard is broken.

Each mutant patches the package to disable one safeguard (a detection rule, a safety stop or
a fitted part of the method), runs the full check list, and is caught only if at least one
check FAILs. A crash is reported separately and does not count as caught: it shows the mutant
broke the code, not that a check noticed the error.

    python3 tools/negative_gate.py
"""

from __future__ import annotations

import contextlib
import io
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import main  # noqa: E402
from nibp_sim import analyze, filters, monitor  # noqa: E402


@contextlib.contextmanager
def patched(target, name, value):
    original = getattr(target, name)
    setattr(target, name, value)
    try:
        yield original
    finally:
        setattr(target, name, original)


def patched_config(name, value):
    """New MonitorConfig instances get `name` forced to `value` unless the caller passes it.

    main.py builds its configs through its own MonitorConfig binding; a frozen dataclass's
    field default cannot be changed after the class is created, so the class name itself is
    wrapped. Explicitly passed values (the invalid-configuration checks) are left alone.
    """
    original = main.MonitorConfig

    def make_config(*args, **kwargs):
        kwargs.setdefault(name, value)
        return original(*args, **kwargs)
    return patched(main, "MonitorConfig", make_config)


def artefact_rejection_off():
    """Motion mask never fires: artefact samples stay in the envelope (equation 14 dead)."""
    return patched(filters, "motion_mask",
                   lambda ac_mmhg, fs_hz: np.zeros(np.shape(ac_mmhg), dtype=bool))


def reinflate_never_triggers():
    """Insufficient-occlusion detection removed: the monitor never re-inflates higher."""
    return patched(analyze, "occlusion_insufficient", lambda *args, **kwargs: False)


def overpressure_stop_removed():
    """Software overpressure stop raised to 350 mmHg: the mechanical relief (330) must catch it."""
    return patched_config("overpressure_limit_mmhg", 350.0)


def leak_never_aborts():
    """Fast-deflation (leak) limit removed: a leaking cuff bleeds to the end unnoticed."""
    return patched_config("rate_max_mmhg_s", 1e9)


def weak_pulse_shown():
    """Weak-pulse floor removed: readings are shown whatever the oscillation amplitude."""
    return patched(analyze, "MOA_MIN_MMHG", 1e-9)


def ratio_levels_swapped():
    """Characteristic ratios applied on the wrong side of the MOA peak (equations 16-17)."""
    original = analyze.ratio_crossings

    def crossings(bin_pressure_mmhg, bin_envelope_mmhg, peak_index, ratio_sbp, ratio_dbp):
        return original(bin_pressure_mmhg, bin_envelope_mmhg, peak_index, ratio_dbp, ratio_sbp)
    return patched(analyze, "ratio_crossings", crossings)


def fit_returns_textbook():
    """Ratio fit replaced by the textbook constants 0.55 / 0.85 with no offset."""
    def fitted(results, sbp_true, dbp_true, ratio_grid_step=0.005):
        return analyze.CharacteristicRatios(0.55, 0.85, 0.0), float("nan")
    return patched(main, "fit_characteristic_ratios", fitted)


MUTANTS = [
    ("M1", "motion-artefact mask never fires", artefact_rejection_off),
    ("M2", "insufficient-occlusion / re-inflate removed", reinflate_never_triggers),
    ("M3", "software overpressure stop at 350 not 300", overpressure_stop_removed),
    ("M4", "leak (fast deflation) abort limit removed", leak_never_aborts),
    ("M5", "weak-pulse floor removed (reading always shown)", weak_pulse_shown),
    ("M6", "SBP/DBP ratio levels swapped at the MOA peak", ratio_levels_swapped),
    ("M7", "ratio fit returns textbook 0.55/0.85", fit_returns_textbook),
]


def run_mutant(make_patch):
    buffer = io.StringIO()
    try:
        with make_patch(), contextlib.redirect_stdout(buffer):
            results = main.run_checks(make_plots=False)
    except Exception as exc:
        return None, f"{type(exc).__name__}: {exc}"
    return [check_id for check_id, ok in results if not ok], None


def main_gate():
    print("NIBP oscillometric analyzer 08 - negative gate (each mutant breaks one safeguard)")
    baseline, crash = run_mutant(contextlib.nullcontext)
    if crash or baseline:
        print(f"baseline: {'crashed: ' + crash if crash else 'FAILING ' + ', '.join(baseline)}")
        return 1
    print("baseline: all checks pass")
    caught = 0
    for mutant_id, description, make_patch in MUTANTS:
        failed, crash = run_mutant(make_patch)
        if crash:
            print(f"  {mutant_id:<4s} {description:<48s} {'CRASHED':<11s} {crash}")
            continue
        verdict = "caught" if failed else "NOT CAUGHT"
        caught += bool(failed)
        print(f"  {mutant_id:<4s} {description:<48s} {verdict:<11s} failing: {', '.join(failed) if failed else '-'}")
    print(f"\n{caught}/{len(MUTANTS)} mutants caught")
    return 0 if caught == len(MUTANTS) else 1


if __name__ == "__main__":
    sys.exit(main_gate())
