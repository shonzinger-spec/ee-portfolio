"""Negative gate: main.py's checks must fail when any one safeguard breaks.

Each mutant patches exactly one safeguard - the control-authority sign,
the slosh mode, a near-zero R (unbounded control), a zero Riccati
solution, a silent wind shear, negative flex damping (unstable plant),
a state-order-swapped gain, or a sign-flipped tracking feedforward -
and re-runs the full check list.  A mutant is CAUGHT only if at least
one check FAILs; a crash is reported separately and does not count.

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
import tvc.lqr as lqr_mod  # noqa: E402
import tvc.plant as plant_mod  # noqa: E402


@contextlib.contextmanager
def patched(target, name, value):
    original = getattr(target, name)
    setattr(target, name, value)
    try:
        yield original
    finally:
        setattr(target, name, original)


@contextlib.contextmanager
def patched_everywhere(name, value, targets=(plant_mod, lqr_mod, main)):
    with contextlib.ExitStack() as stack:
        for t in targets:
            if hasattr(t, name):
                stack.enter_context(patched(t, name, value))
        yield


def control_sign_flipped():
    real = plant_mod.build_plant

    def bad():
        p = real()
        p.B = -p.B
        return p
    return patched_everywhere("build_plant", bad)


def slosh_mode_removed():
    """Slosh block kept stable but decoupled from the rigid body."""
    real = plant_mod.build_plant

    def bad():
        p = real()
        p.A[3, :] = 0.0
        p.A[3, 2] = -p.ws * p.ws
        p.A[3, 3] = -2 * p.zs * p.ws
        return p
    return patched_everywhere("build_plant", bad)


def r_near_zero():
    return patched(main, "R", np.array([[1e-6]]))


def riccati_zeroed():
    def bad(A, B, Q, R):
        return np.zeros((1, A.shape[0])), np.zeros((A.shape[0], A.shape[0]))
    return patched_everywhere("lqr_gain", bad, targets=(lqr_mod, main))


def wind_silent():
    def bad(t):
        return 0.0
    return patched_everywhere("gust", bad)


def flex_unstable():
    real = plant_mod.build_plant

    def bad():
        p = real()
        p.A[5, 5] = +2 * 0.02 * p.wf     # negative damping -> Re > 0
        return p
    return patched_everywhere("build_plant", bad)


def gain_state_order_swapped():
    real = lqr_mod.lqr_gain

    def bad(A, B, Q, R):
        K, X = real(A, B, Q, R)
        return K[:, ::-1], X
    return patched_everywhere("lqr_gain", bad, targets=(lqr_mod, main))


def feedforward_sign_flipped():
    real = lqr_mod.tracking_feedforward

    def bad(A, B, C, K):
        return -real(A, B, C, K)
    return patched_everywhere("tracking_feedforward", bad,
                              targets=(lqr_mod, main))


MUTANTS = [
    ("M1", "control authority sign flipped", control_sign_flipped),
    ("M2", "slosh mode removed", slosh_mode_removed),
    ("M3", "R near zero (unbounded control)", r_near_zero),
    ("M4", "Riccati solution zeroed", riccati_zeroed),
    ("M5", "wind shear silent", wind_silent),
    ("M6", "flex damping negative (unstable)", flex_unstable),
    ("M7", "gain state order swapped", gain_state_order_swapped),
    ("M8", "feedforward sign flipped", feedforward_sign_flipped),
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
    print("Rocket TVC LQR 75 - negative gate (each mutant breaks one "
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
