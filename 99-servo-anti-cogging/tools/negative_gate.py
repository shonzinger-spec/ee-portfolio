"""Negative gate: main.py's checks must fail when any one safeguard breaks.

Each mutant patches exactly one safeguard - the linear interpolation law,
the map sign convention, the direction-pairing identity, the map resolution,
the multi-revolution averaging, the runtime feed-forward application, the
anti-windup pair, or the encoder-to-map angle alignment - and re-runs the
full check list.  A mutant is CAUGHT only if at least one check FAILs; a
crash is reported separately (a crash shows the mutant broke the code, not
that a check noticed the error).

Boundary reasoning the mutants deliberately respect:

- M2 negates the finished map (not the raw estimate): the map's stored
  values are the negated cogging estimate, so flipping the stored sign is
  the realistic "sign convention" bug - the drive then ADDS cogging
  instead of cancelling it and the velocity ripple roughly doubles.
- M4 uses 360 bins, not 180: 180 bins would crash CompensationMap.validate
  (n_bins < 6 x cogging order 60 - a crash, not a catch), and 360 is the
  smallest legal-but-degenerate map: the order-180 third harmonic is then
  sampled at 2 points per period and aliases, which C01's harmonic
  recovery check catches.
- M5 keeps skip_revolutions < revolutions (2 used revs, 1 used per
  direction would be skip>=revs and crash validation).  One used
  revolution per direction leaves ~29 transducer samples per bin:
  paired noise ~0.26 mN*m RMS per bin against the 0.30 limit - caught by
  C01, while the 16-revolution gate sits at ~0.21 including its residue.
- M7 removes BOTH halves of the anti-windup pair (the conditional
  integration freeze and the integral clamp); with the clamp alone left
  armed the windup is bounded to 0.6 N*m and E03 still passes - the pair
  is the safeguard, not either half.
- M8 shifts the runtime lookup angle by one bin (0.25 deg), the classic
  mounting/alignment error: the order-60 fundamental is then phase-shifted
  by 15 degrees at the lookup, so the FF partially cancels and partially
  injects - R01/R02 catch it while C01 (calibration-time recovery) stays
  green, which is exactly why the runtime checks exist.

    python3 tools/negative_gate.py
"""

from __future__ import annotations

import contextlib
import dataclasses
import io
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import main  # noqa: E402
from servo_cogging import DriveConfig  # noqa: E402
from servo_cogging import calibrate as cal_mod  # noqa: E402
from servo_cogging import drive as drive_mod  # noqa: E402
from servo_cogging.feedforward import interpolate_map  # noqa: E402


@contextlib.contextmanager
def patched(target, name, value):
    original = getattr(target, name)
    setattr(target, name, value)
    try:
        yield original
    finally:
        setattr(target, name, original)


def nearest_lookup(map_, theta):
    """Zero-order hold instead of linear interpolation."""
    n = map_.n_bins
    w = map_.bin_width_rad
    u = np.mod(theta, 2.0 * np.pi) / w
    return map_.values_nm[np.mod(np.floor(u).astype(np.int64), n)]


def nearest_scalar(map_, theta):
    n = map_.n_bins
    w = map_.bin_width_rad
    import math as _m
    u = _m.fmod(theta, 2.0 * np.pi)
    if u < 0.0:
        u += 2.0 * np.pi
    return float(map_.values_nm[int(u / w) % n])


def interpolation_law_broken():
    """Linear interpolation replaced by a nearest-bin lookup: the FF
    becomes a staircase, the interpolation error jumps from the
    |f''|w^2/8 bound (E01) to a sawtooth of order k*w/2 amplitude, and the
    runtime ripple checks (R01/R02) see the injected high-order content."""
    combo = contextlib.ExitStack()
    combo.enter_context(patched(drive_mod, "interpolate_scalar", nearest_scalar))
    combo.enter_context(patched(main, "interpolate_map", nearest_lookup))
    return combo


def map_sign_inverted():
    """The stored map sign flipped: the drive adds the cogging estimate
    instead of subtracting it, so the shaft sees ~2x cogging.  R01/R02
    fail outright (ripple roughly doubles instead of shrinking) and C01's
    recovery check sees an anti-correlated map."""
    real = main.run_calibration

    def flipped(*args, **kwargs):
        res = real(*args, **kwargs)
        res.map = dataclasses.replace(res.map,
                                      values_nm=-res.map.values_nm)
        return res

    return patched(main, "run_calibration", flipped)


def direction_pairing_broken():
    """The CW/CCW pairing replaced by the CW mean alone: the Coulomb +
    viscous offset (+b*w +T_c ~ 6.2 mN*m) leaks into every bin as a DC.
    C02 pins the paired DC to 0.02 mN*m; C03's RMS match fails alongside."""
    cw_only = lambda a, b: a
    return patched(cal_mod, "pair_directions", cw_only)


def map_resolution_coarse():
    """360 bins instead of 1440: the order-180 third harmonic collapses to
    2 samples per period and aliases - the recovered amplitude/phase is
    garbage while every earlier stage looks healthy.  180 bins would crash
    map validation (a crash, not a catch)."""
    return patched(main, "CAL",
                   dataclasses.replace(main.CAL, n_bins=360))


def averaging_thinned():
    """One used revolution per direction instead of 16: ~29 transducer
    samples per bin leave ~0.26 mN*m of paired noise on top of the ~1 mN*m
    single-pass loop residue - C01's bin-residual limit (0.30) catches it
    while the full gate sits at 0.21."""
    return patched(main, "CAL",
                   dataclasses.replace(main.CAL,
                                       revolutions_per_direction=2,
                                       skip_revolutions=1))


def feedforward_bypassed():
    """The map is loaded and validated but never applied - the wiring
    harness fault anti-cogging commissioning actually hunts.  Every
    runtime improvement check (R01/R02/R03) fails while the calibration
    checks stay green, separating 'learned a good map' from 'applied it'."""

    class BypassServo(drive_mod.VelocityServo):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.feedforward = False       # map loaded, never applied

    return patched(main, "VelocityServo", BypassServo)


def anti_windup_removed():
    """Both anti-windup halves disabled (freeze + clamp): the violent
    100 rad/s step winds the integrator to tens of N*m and the axis
    overshoots by ~100 rad/s - E03's 10 rad/s bound catches it.  With the
    clamp left armed the windup is bounded and E03 passes, which is why
    the mutant removes the pair."""
    combo = contextlib.ExitStack()
    combo.enter_context(patched(drive_mod, "ANTI_WINDUP", False))
    combo.enter_context(patched(main, "DRIVE",
                                DriveConfig(integral_limit_nm=50.0)))
    return combo


def encoder_alignment_offset():
    """The map lookup reads one bin (0.25 deg) away from the true shaft
    angle - a mounting/alignment error.  The order-60 FF is then 15
    degrees out of phase: partial cancellation plus injection.  The shift
    corrupts both the pass-2 learning drag (C01/C03 catch the skewed map
    recovery) and the runtime cancellation (R01/R02 the residual ripple)."""
    real = drive_mod.interpolate_scalar

    def shifted(map_, theta):
        return real(map_, theta + map_.bin_width_rad)

    return patched(drive_mod, "interpolate_scalar", shifted)


MUTANTS = [
    ("M1", "interpolation law broken (nearest-bin staircase)",
     interpolation_law_broken),
    ("M2", "map sign inverted (drive adds cogging)",
     map_sign_inverted),
    ("M3", "direction pairing broken (CW mean only)",
     direction_pairing_broken),
    ("M4", "map resolution 1440 -> 360 bins (order-180 aliases)",
     map_resolution_coarse),
    ("M5", "averaging thinned 16 -> 2 revs/direction",
     averaging_thinned),
    ("M6", "feed-forward bypassed (map loaded, never applied)",
     feedforward_bypassed),
    ("M7", "anti-windup removed (freeze + clamp)",
     anti_windup_removed),
    ("M8", "encoder-to-map angle offset one bin",
     encoder_alignment_offset),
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
    print("Servo anti-cogging calibration 99 - negative gate (each mutant "
          "breaks one safeguard)")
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
