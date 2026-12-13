"""Negative gate: main.py's checks must fail when any one safeguard is broken.

Each mutant patches the package (or main.py's frozen configuration) to disable
exactly one safeguard - the look-ahead delay, the attack time constant, the
release time constant, the soft knee, the compression ratio, the output
limiter, the crossover-pair complementarity or the reduction ceiling - and
runs the full check list. A mutant is caught only if at least one check FAILs.
A crash is reported separately and does not count as caught: it shows the
mutant broke the code, not that a check noticed the error.

Boundary reasoning the mutants deliberately respect (the reason each value is
what it is):

- main.py mirrors the design constants (ATTACK_MS, RELEASE_MS, ...) as module
  literals next to the CompressorConfig instance, so a config mutant makes the
  PIPELINE drift away from the pinned design values - exactly the silent
  divergence the checks exist to catch. Mutants replace main.CFG itself (built
  at import time) with dataclasses.replace(...), which re-runs validation;
  editing the frozen class defaults is impossible, and wrapping the class (the
  09 pattern) is not needed because every check builds its pipeline through
  build_pipeline() -> HearingAidPipeline(main.CFG).
- M5 sets the ratio to 2.2:1, not 2.1:1. C02's slope tolerance is 0.03, and a
  2.1:1 law deviates from 1/2 by only 0.0238 - inside the window, so the gate
  would stay armed and the mutant would be NOT CAUGHT. 2.2:1 deviates 0.0455
  and fails. The same arithmetic is why M2 uses 8 ms (a 6.5 ms attack lands
  within A02's 30 % window of ln(9) x 5 ms by 0.01 ms - right on the boundary).
- M6 removes the limiter's gain reduction itself instead of raising its
  ceiling: the ceiling is validated to [-20, 0] dBFS, so a raised ceiling
  would crash CompressorConfig's __post_init__ (a crash, not a catch), and a
  ceiling of exactly 0 dBFS still engages on the shout/slam peaks (0.89
  amplitude ceiling, peaks above it).
- M7 skews one crossover pair by 1.2x, not 1.05x. The power-sum flatness
  check (S02, tolerance 1e-9) catches essentially any skew - even 1.05x fails
  S02/S04 - but 1.05x leaves the band edge at -3.45 dB, inside S01's 0.6 dB
  window; 1.2x is the smallest round skew that visibly breaks ALL four
  crossover checks, which is the honest "crossover sum" failure.

    python3 tools/negative_gate.py
"""

from __future__ import annotations

import contextlib
import dataclasses
import io
import sys
from pathlib import Path

import numpy as np
from scipy import signal as sp_signal

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import main  # noqa: E402
from hearing_dsp import crossovers, pipeline  # noqa: E402


@contextlib.contextmanager
def patched(target, name, value):
    original = getattr(target, name)
    setattr(target, name, value)
    try:
        yield original
    finally:
        setattr(target, name, original)


def patched_config(**overrides):
    """main.CFG rebuilt with the given fields replaced (validation re-runs).

    run_checks() and build_pipeline() read CFG as a module global at call
    time, so swapping the module attribute redirects every check. Explicitly
    constructed configurations (the invalid-configuration cases of V01) are
    untouched.
    """
    new_cfg = dataclasses.replace(main.CFG, **overrides)
    return patched(main, "CFG", new_cfg)


def lookahead_removed():
    """Look-ahead delay set to 0 ms: the audio is no longer delayed, so the
    gain cannot anticipate a transient and the burst onset overshoot jumps
    from 3.4 dB to the 7.4 dB no-look-ahead level (A03 fails on its
    with-look-ahead limit). E03's impulse evidence disappears with it - 0/7
    bands reach 1.5 dB of reduction at the one-sample impulse because the
    5 ms attack is still ramping when the impulse has passed; anticipation is
    what buys the band gains their head start. The sustained-loud check E04
    still passes (the limiter's own 2 ms look-ahead carries it), and the
    latency budget L01 does NOT catch the mutant: with 0 ms of AGC look-ahead
    the budget shrinks by the same 3 ms the measured latency does."""
    return patched_config(lookahead_ms=0.0)


def attack_time_constant_doubled():
    """Attack time constant 8 ms instead of 5 ms: the measured 10-90 % attack
    rises to ln(9) x 8 = 17.6 ms, 6.6 ms away from the pinned design value
    (A02 tolerates 3.3 ms). 6.5 ms would NOT disable the gate - it lands
    within 0.01 ms of A02's tolerance edge - so 8 ms is the smallest round
    value that reliably breaks it. The impulse check E03 fails alongside
    (0/7 bands reduce in time: attack speed IS the AGC's impulse response),
    while A03 survives at 4.66 dB - just under its 5 dB limit - which keeps
    this mutant's signature distinct from M1's."""
    return patched_config(attack_ms=8.0)


def release_time_constant_cut():
    """Release time constant 30 ms instead of 100 ms: the measured 10-90 %
    release drops to ln(9) x 30 = 65.9 ms (A02 tolerates 22.0 ms of drift) and
    the envelope now falls 8.69 dB per 30 ms, so over the check's pinned
    100 ms window it drops ~29 dB instead of 8.69 (A04). Both failing checks
    target the release safeguard; the scene checks (D03's 0.5 s recovery)
    cannot see it because 0.5 s is 16 taus even at 30 ms."""
    return patched_config(release_ms=30.0)


def knee_removed():
    """Knee width 0 dB (hard knee): the reduction turns on at the full 1-1/R
    slope right at the threshold, so the below-threshold slope C03 measures
    goes to 0 (its window is 0.05-0.30) and the static I/O points near the
    knee no longer match the pinned 8 dB-knee law (C01). A tiny knee (0.5 dB)
    would NOT disable the gate - C03's below-threshold slope would still sit
    in its window - so the knee must actually be gone."""
    return patched_config(knee_width_db=0.0)


def ratio_shallow():
    """Ratio 2.2:1 instead of 2:1: the static I/O check C01 catches it
    outright - worst |measured reduction - law| 1.42 dB against a 0.15 dB
    tolerance. The dedicated slope check C02 does NOT fire at 2.2:1: its
    5-point fit over env in [-37, -10] dBFS mixes knee- and ceiling-adjacent
    points and reads 0.4926 (ratio 2.03:1, inside the 0.03 window), and even
    2.1:1 - slope deviation 0.0238 - would be caught only by C01 (0.86 dB
    worst, 0.0238 x 36 dB of divergence above the knee). The ratio
    safeguard's workhorse is the static law check; C02's fit window absorbs
    small ratio shifts, which is disclosed here rather than hidden."""
    return patched_config(comp_ratio=2.2)


def limiter_disarmed():
    """The broadband output limiter turned into a transparent passthrough:
    gain exactly 1, zero reduction, never engaged. The catch lands on E03 and
    E04 - the impulse peaks at 0.999 with the hard output guard used twice
    (status OUTPUT_GUARD, the flag that says the limiter failed), and the
    sustained too-loud tail sits at 0.935 against the 0.891 ceiling. The
    shout and slam stay under 1.0 on the per-band AGC alone (D02/D03 still
    pass: minimum 15.7 dB of band reduction) - which is precisely why the
    limiter exists for the fast cases the AGC cannot follow. Raising the
    ceiling instead would NOT disarm the limiter: the ceiling is validated to
    [-20, 0] dBFS, so anything above 0 dBFS crashes the frozen config (a
    crash, not a catch), and 0 dBFS itself still engages on peaks above its
    0.891 amplitude. Only removing the reduction neutralises the safeguard."""
    real = pipeline.OutputLimiter

    class PassthroughLimiter(real):
        def process(self, x):
            x = np.asarray(x, dtype=float)
            info = {"max_reduction_db": 0.0, "engaged": False,
                    "delay_samples": self.delay_samples,
                    "reduction_db": np.zeros(x.size)}
            return x.copy(), info

    return patched(pipeline, "OutputLimiter", PassthroughLimiter)


def crossover_pair_skewed():
    """The 1200 Hz split's high-pass redesigned 20 % above its low-pass corner
    (1440 vs 1200 Hz): the complementary identity |LP|^2 + |HP|^2 = 1 breaks
    around the corner (the sum dips to ~0.82), so the power-sum flatness (S02),
    the noise-energy partition (S04), the -3 dB band-edge level at 1200 Hz
    (about -4.9 dB, outside S01's 0.6 dB window) and the direct pair check
    (S03) all fail. Only this one edge is skewed - the rest of the bank stays
    exactly complementary, so a bank-wide cheat could not hide behind it."""
    original_pair = crossovers.design_edge_pair

    def skewed_pair(corner_hz, fs_hz):
        lp, hp = original_pair(corner_hz, fs_hz)
        if corner_hz == 1200.0:
            hp = sp_signal.butter(2, corner_hz * 1.2, btype="highpass",
                                  fs=fs_hz, output="sos")
        return lp, hp

    combo = contextlib.ExitStack()
    combo.enter_context(patched(crossovers, "design_edge_pair", skewed_pair))
    combo.enter_context(patched(main, "design_edge_pair", skewed_pair))
    return combo


def reduction_ceiling_trimmed():
    """Per-band reduction ceiling 16 dB instead of 18 dB: loud bands pin at
    16 dB, so the ceiling check C04 (which requires the full-scale band to
    sit at the 18 dB design ceiling) fails and the static I/O points beyond
    the new saturation level drift off the pinned law (C01). C02 fails as a
    physical consequence - the 16 dB saturation level (-46 + 32 = -14 dBFS)
    lands inside its fit region and flattens the fitted slope. A trim to
    17 dB would still be caught by C04, which pins the design value exactly;
    16 dB just makes the C01 divergence unambiguous too."""
    return patched_config(max_gain_reduction_db=16.0)


MUTANTS = [
    ("M1", "look-ahead removed (gain no longer anticipates)",
     lookahead_removed),
    ("M2", "attack time constant 8 ms instead of 5 ms",
     attack_time_constant_doubled),
    ("M3", "release time constant 30 ms instead of 100 ms",
     release_time_constant_cut),
    ("M4", "soft knee removed (hard knee at the threshold)", knee_removed),
    ("M5", "compression ratio 2.2:1 instead of 2:1", ratio_shallow),
    ("M6", "output limiter disarmed (transparent passthrough)",
     limiter_disarmed),
    ("M7", "crossover pair skewed: HP corner 1.2x LP at 1200 Hz",
     crossover_pair_skewed),
    ("M8", "reduction ceiling trimmed 18 dB -> 16 dB", reduction_ceiling_trimmed),
]


def run_mutant(make_patch):
    buffer = io.StringIO()
    try:
        with make_patch(), contextlib.redirect_stdout(buffer):
            results = main.run_checks(make_plots=False)
    except Exception as exc:  # noqa: BLE001 - a crash IS a result here
        return None, f"{type(exc).__name__}: {exc}"
    return [check_id for check_id, ok in results if not ok], None


def main_gate():
    print("Hearing-aid multiband compressor 16 - negative gate (each mutant "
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
