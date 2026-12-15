"""Negative gate: main.py's checks must fail when any one safeguard breaks.

Each mutant patches exactly one safeguard - B-dot sign, dipole structure,
dead estimator, wrong reference frame, no rod saturation, wrong gravity
constant, no quaternion normalization, stale control rate - and re-runs
the full check list.  A mutant is CAUGHT only if at least one check
FAILs; a crash is reported separately and does not count.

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
import adcs.bdot as bdot_mod  # noqa: E402
import adcs.dynamics as dyn_mod  # noqa: E402
import adcs.orbit as orb_mod  # noqa: E402


@contextlib.contextmanager
def patched(target, name, value):
    original = getattr(target, name)
    setattr(target, name, value)
    try:
        yield original
    finally:
        setattr(target, name, original)


@contextlib.contextmanager
def patched_everywhere(name, value, targets):
    with contextlib.ExitStack() as stack:
        for t in targets:
            if hasattr(t, name):
                stack.enter_context(patched(t, name, value))
        yield


def bdot_sign_flipped():
    return patched(main, "K_BDOT", -main.K_BDOT)


def dipole_structure_broken():
    """Drop the 3(m.r_hat)r_hat term (monopole-like field)."""
    def bad(r):
        rn = np.linalg.norm(r)
        return -(orb_mod.MU0_4PI_M / rn ** 3) * orb_mod.M_DIPOLE
    return patched_everywhere("dipole_field_eci", bad,
                              targets=(orb_mod, main))


def estimator_dead():
    def bad(self, b_body):
        return np.zeros(3)
    return patched(bdot_mod.BdotController, "update", bad)


def wrong_frame():
    def bad(q):
        return np.eye(3)
    return patched_everywhere("quat_to_dcm", bad,
                              targets=(dyn_mod, main))


def no_rod_saturation():
    def bad(self, b_body):
        if self.prev_b is None:
            self.b_dot = np.zeros(3)
        else:
            self.b_dot = (b_body - self.prev_b) / self.dt
        self.prev_b = b_body.copy()
        b2 = float(np.dot(b_body, b_body))
        return -self.k * self.b_dot / b2 if b2 > 0 else np.zeros(3)
    return patched(bdot_mod.BdotController, "update", bad)


def wrong_mu():
    return patched_everywhere("MU_EARTH", orb_mod.MU_EARTH * 1.1,
                              targets=(orb_mod, main))


def no_quat_normalization():
    def bad(q):
        return q / np.linalg.norm(q) if np.linalg.norm(q) > 0 else q
    real = dyn_mod.quat_normalize

    def broken(q):
        return q          # no normalization
    return patched_everywhere("quat_normalize", broken,
                              targets=(dyn_mod,))


def stale_control_rate():
    return patched(main, "FS_CTRL", 0.2)


MUTANTS = [
    ("M1", "B-dot sign flipped", bdot_sign_flipped),
    ("M2", "dipole 3(m.r)r term dropped", dipole_structure_broken),
    ("M3", "B-dot estimator dead", estimator_dead),
    ("M4", "field used in wrong frame", wrong_frame),
    ("M5", "rod saturation removed", no_rod_saturation),
    ("M6", "gravitational parameter wrong", wrong_mu),
    ("M7", "quaternion not normalized", no_quat_normalization),
    ("M8", "control rate stale (0.2 Hz)", stale_control_rate),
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
    print("CubeSat B-dot 71 - negative gate (each mutant breaks one "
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
