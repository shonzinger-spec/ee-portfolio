"""Negative gate: main.py's checks must fail when any one safeguard breaks.

Each mutant patches exactly one safeguard - the cross-track sign, the
heading-error sign, the steering gain, the tracker's seam wraparound, the
steering rate limit, the Stanley control point, the k_soft creep guard,
the encoder-to-map wheelbase alignment, or the heading wraparound - and
re-runs the full check list.  A mutant is CAUGHT only if at least one
check FAILs; a crash is reported separately and does not count.

Boundary reasoning the mutants deliberately respect:

- M1/M2 flip ONE term of delta = psi_e - atan2(k*e_ct, v + k_soft) each:
  the loop then feeds back with the wrong sign and the AGV leaves the
  path within metres - S01 (convergence) and S03 (lap quality) catch it
  while the map checks (M01/M02) stay green.
- M3 raises k 10x: with the 50 ms steering lag and 100 Hz loop, a gain of
  10 1/s asks for full-lock corrections from centimetre errors and the
  steering chatters - S03's max-error bound catches the corner overshoot.
- M4 clamps the tracker's search window at the table edges instead of
  wrapping it: the nearest point jumps ~58 m at the start/finish line,
  the lap counter never fires, and S03's laps==1 requirement fails.
- M5 removes the steering rate limit: the 0.5 m slip kick then commands
  an ~11 degree step in one 10 ms tick (1.1 krpm of steering slew) and
  E03's 120 deg/s rate bound catches it on the kick scenario.
- M6 measures cross-track at the REAR axle: on the tightest corner the
  front axle naturally rides ~L^2/(2R) = 0.27 m outside the rear-axle
  line, so the controller converges the wrong point - S04's 50 mm corner
  bound catches the steady offset.
- M7 removes k_soft: the creep case (v = 0, e = 1 m) commands a full
  90 degree slam instead of atan2(k*e, k_soft) = 63 deg - E02's 75 deg
  bound catches it while every other scenario is unaffected.
- M8 puts the Stanley control point at half wheelbase: the steady corner
  heading term halves and the cross-track grows until the atan term
  supplies the missing ~12 deg - about 0.4 m of corner cutting, caught
  by S04.
- M9 reintroduces the naive fmod wraparound (wrap_pi without the
  negative-branch fix): at the +/-180 degree tangent seam of the
  rectangular circuit the heading error flips by 2*pi and the AGV
  U-turns off the path - exactly the bug found and fixed during this
  project's bring-up; S03/S04 catch it.

    python3 tools/negative_gate.py
"""

from __future__ import annotations

import contextlib
import dataclasses
import io
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import main  # noqa: E402
from agv_stanley import simulate as sim_mod  # noqa: E402
from agv_stanley import stanley as st_mod  # noqa: E402
from agv_stanley import vehicle as veh_mod  # noqa: E402
from agv_stanley.path import PathConfig, PathTracker  # noqa: E402
from agv_stanley.stanley import StanleyConfig, StanleyController, wrap_pi  # noqa: E402

# captured BEFORE any patching: the mutants below replace .command and must
# delegate to the unpatched implementation (calling the patched name recurses)
_ORIGINAL_COMMAND = st_mod.StanleyController.command


@contextlib.contextmanager
def patched(target, name, value):
    original = getattr(target, name)
    setattr(target, name, value)
    try:
        yield original
    finally:
        setattr(target, name, original)


def cross_track_sign_flipped():
    """The cross-track term added instead of subtracted: a 1 m left
    offset steers further LEFT - positive feedback, divergent."""
    def flipped(self, x, y, psi, v):
        delta, e_ct, psi_e, idx = _ORIGINAL_COMMAND(
            self, x, y, psi, v)
        return (psi_e + math.atan2(self.cfg.k_gain * e_ct,
                                   v + self.cfg.k_soft_m_s),
                e_ct, psi_e, idx)
    return patched(st_mod.StanleyController, "command", flipped)


def heading_term_sign_flipped():
    """The heading term negated: an aligned-but-offset AGV first yaws
    away from the path direction; combined with M1's twin this is the
    classic sign-convention accident when porting the law."""
    def flipped(self, x, y, psi, v):
        delta, e_ct, psi_e, idx = _ORIGINAL_COMMAND(
            self, x, y, psi, v)
        return (-psi_e - (delta - psi_e), e_ct, psi_e, idx)
    return patched(st_mod.StanleyController, "command", flipped)


def gain_ten_times_too_high():
    """k = 10 1/s instead of 1.0: with the 50 ms steering lag the loop is
    marginally stable and the corner tracking stays surprisingly close -
    what actually catches it is E02's creep bound, because the parked-AGV
    cross-track term atan2(k*e, k_soft) scales with k (87 deg at k = 10
    against the 75 deg limit).  The gain is part of the creep safeguard's
    contract; the tracking scenarios' tolerance is disclosed as NOT
    catching this mutant."""
    return patched(main, "CTRL_CFG", StanleyConfig(k_gain=10.0))


def tracker_seam_clamped():
    """The local search window clamped at the table edges instead of
    wrapped: crossing the start/finish line, the nearest point can only
    be found on the wrong side, e_ct jumps ~58 m and the lap counter
    never fires (S03 requires laps == 1)."""
    class ClampedTracker(PathTracker):
        def nearest(self, x, y):
            path = self.path
            n = path.n_samples
            w = self.cfg.search_window_samples
            lo = max(0, self.last_idx - w)
            hi = min(n - 1, self.last_idx + w)
            best_i, best_d2 = self.last_idx, float("inf")
            for i in range(lo, hi + 1):
                dx = x - path.x_m[i]
                dy = y - path.y_m[i]
                d2 = dx * dx + dy * dy
                if d2 < best_d2:
                    best_d2, best_i = d2, i
            self.last_idx = best_i
            txv, tyv = path.tangent(best_i)
            dx = x - path.x_m[best_i]
            dy = y - path.y_m[best_i]
            return best_i, -tyv * dx + txv * dy

    combo = contextlib.ExitStack()
    combo.enter_context(patched(st_mod, "PathTracker", ClampedTracker))
    combo.enter_context(patched(sim_mod, "PathTracker", ClampedTracker))
    return combo


def steer_rate_limit_removed():
    """The rate limiter bypassed (target jumps straight to the command):
    the slip-kick scenario then slews the steering ~11 degrees in a single
    10 ms tick - 1.1 krpm against E03's 120 deg/s bound."""
    real_step = veh_mod.KinematicBicycle.step

    def unrate(self, delta_cmd_rad, v_ref_m_s):
        self._delta_target = max(-self.cfg.steer_angle_max_rad,
                                 min(self.cfg.steer_angle_max_rad,
                                     delta_cmd_rad))
        return real_step(self, self._delta_target, v_ref_m_s)

    return patched(veh_mod.KinematicBicycle, "step", unrate)


def cross_track_at_rear_axle():
    """The control point moved to the rear axle: on the tight corner the
    front axle rides ~L^2/(2R) = 0.27 m outside the converged line and
    S04's 50 mm corner bound fails."""
    def rear(self, x, y, psi, v):
        return StanleyController.command(self, x, y, psi, v)

    cfg = StanleyConfig(cross_track_front_axle=False)
    combo = contextlib.ExitStack()
    combo.enter_context(patched(main, "CTRL_CFG", cfg))
    combo.enter_context(patched(st_mod, "StanleyConfig", lambda **kw: cfg))
    return combo


def creep_softening_removed():
    """k_soft = 0: atan2(k*e, 0) = 90 deg at standstill - the parked-AGV
    slam E02 exists to catch (75 deg bound)."""
    return patched(main, "CTRL_CFG", StanleyConfig(k_soft_m_s=0.0))


def control_point_half_wheelbase():
    """Cross-track measured at L/2 instead of L (a mounting/geometry
    error): the steady corner heading term halves and the cross-track
    grows to ~0.4 m to compensate - S04 catches the corner cutting."""
    real_command = st_mod.StanleyController.command

    def half(self, x, y, psi, v):
        # shift the reported front axle by pretending the wheelbase is L/2
        x_f = x + (self.wheelbase_m / 2.0) * math.cos(psi)
        y_f = y + (self.wheelbase_m / 2.0) * math.sin(psi)
        idx, e_ct = self.tracker.nearest(x_f, y_f)
        theta_t = math.atan2(self.path.ty[idx], self.path.tx[idx])
        psi_e = wrap_pi(theta_t - psi)
        delta = psi_e - math.atan2(self.cfg.k_gain * e_ct,
                                   v + self.cfg.k_soft_m_s)
        return delta, e_ct, psi_e, idx

    return patched(st_mod.StanleyController, "command", half)


def heading_wraparound_naive():
    """The pre-fix wraparound: fmod(a + pi, 2*pi) - pi without the
    negative branch.  At the +/-180 degree tangent seam the heading error
    flips by 2*pi and the AGV U-turns off the circuit."""
    def naive(angle):
        return math.fmod(angle + math.pi, 2.0 * math.pi) - math.pi

    return patched(st_mod, "wrap_pi", naive)


MUTANTS = [
    ("M1", "cross-track sign flipped (steers away from path)",
     cross_track_sign_flipped),
    ("M2", "heading term sign flipped",
     heading_term_sign_flipped),
    ("M3", "k_gain 10x too high (1.0 -> 10.0 1/s)",
     gain_ten_times_too_high),
    ("M4", "tracker seam wraparound clamped",
     tracker_seam_clamped),
    ("M5", "steering rate limit removed",
     steer_rate_limit_removed),
    ("M6", "cross-track at rear axle (control point wrong)",
     cross_track_at_rear_axle),
    ("M7", "k_soft removed (creep slam to 90 deg)",
     creep_softening_removed),
    ("M8", "control point at half wheelbase",
     control_point_half_wheelbase),
    ("M9", "heading wraparound naive fmod (pre-fix bug)",
     heading_wraparound_naive),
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
    print("AGV Stanley steering 97 - negative gate (each mutant breaks one "
          "safeguard)")
    baseline, crash = run_mutant(contextlib.nullcontext)
    if crash or baseline:
        print(f"baseline: {'crashed: ' + crash if crash else 'FAILING ' + ', '.join(baseline)}")
        return 1
    print("baseline: all checks pass")
    caught = 0
    for mutant_id, description, make_patch in MUTANTS:
        failed, crash = run_mutant(make_patch)
        if crash:
            print(f"  {mutant_id:<4s} {description:<52s} {'CRASHED':<11s} {crash}")
            continue
        verdict = "caught" if failed else "NOT CAUGHT"
        caught += bool(failed)
        print(f"  {mutant_id:<4s} {description:<52s} {verdict:<11s} "
              f"failing: {', '.join(failed) if failed else '-'}")
    print(f"\n{caught}/{len(MUTANTS)} mutants caught")
    return 0 if caught == len(MUTANTS) else 1


if __name__ == "__main__":
    sys.exit(main_gate())
