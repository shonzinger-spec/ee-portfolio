"""Negative gate: main.py's checks must fail when any one safeguard is broken.

Each mutant patches the package (or main.py's configuration) to disable exactly one
safeguard - the band-pass selectivity, the rolling-RMS window, the dwell logic, the
quality gates, the blink rejection, the threshold calibration, the mains detector or
the drowsiness gate - and runs the full check list. A mutant is caught only if at
least one check FAILs. A crash is reported separately and does not count as caught:
it shows the mutant broke the code, not that a check noticed the error.

Two traps the mutants deliberately avoid (the reason each is built the way it is):

- Config mutants replace main.ENGINE_CFG itself. main.py builds that instance at
  import time, so wrapping the EngineConfig CLASS (the 09 pattern) would not be seen
  by the checks; and a frozen dataclass's field default cannot be changed after the
  class exists. dataclasses.replace keeps the validation running.
- The quality-gate mutant makes every gate PASS, not stricter. A stricter limit on a
  gate that is already failing for the scenario does not re-open the verdict: the
  scenario's hops are already withheld either way, so only an always-pass gate (or
  thresholds beyond every reachable value) actually disarms the safeguard.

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
from eeg_alpha import analyze, filters, quality  # noqa: E402


@contextlib.contextmanager
def patched(target, name, value):
    original = getattr(target, name)
    setattr(target, name, value)
    try:
        yield original
    finally:
        setattr(target, name, original)


def patched_config(**overrides):
    """main.ENGINE_CFG rebuilt with the given fields replaced (validation re-runs).

    simulate() and run_checks() read ENGINE_CFG as a module global at call time,
    so swapping the module attribute redirects every check. Explicitly built
    EngineConfig instances (the invalid-configuration checks) are untouched.
    """
    new_cfg = dataclasses.replace(main.ENGINE_CFG, **overrides)
    return patched(main, "ENGINE_CFG", new_cfg)


def always_false_channels(ring_or_block, *args, **kwargs):
    return np.zeros(np.shape(ring_or_block)[-1], dtype=bool)


def bandpass_selectivity_widened():
    """Alpha band-pass widened to 8.5-13 Hz: the 13.9 Hz beta edge is no longer
    rejected (about -19 dB instead of -39), so S01's selectivity numbers fail.
    The passband centre and roll-off still look fine - only the edge rejection
    gives the mutant away."""
    def wide_sos(fs_hz):
        return sp_signal.butter(8, [8.5, 13.0], btype="bandpass", fs=fs_hz,
                                output="sos")
    combo = contextlib.ExitStack()
    combo.enter_context(patched(filters, "design_alpha_sos", wide_sos))
    combo.enter_context(patched(main, "design_alpha_sos", wide_sos))
    return combo


def rms_window_wrong_length():
    """Rolling RMS window of 2 s instead of 0.5 s (500 samples, not 125): the S04
    grid check pins the window length, and an envelope that sluggish no longer
    follows the Berger transitions it exists to track."""
    return patched_config(rms_window_s=2.0)


def dwell_logic_bypassed():
    """Engage dwell cut to one hop (0.125 s): a single hop above the threshold
    engages the alert, so the 1.0 s persistence the S06 sequence requires is
    gone, near-threshold excursions flicker the alert (E10) and the theta
    leakage of a drowsy session can engage it (E09). Setting the dwell to 0 s
    instead would be a cruder break: _above >= 0 engages on EVERY hop, even
    below the threshold, and half the suite fails for that degenerate reason."""
    return patched_config(engage_dwell_s=0.125)


def quality_gates_always_pass():
    """Every withholding gate neutralised: no flat electrode, no rail pinning, no
    drift, no out-of-range amplitude, no pop can ever unscore a hop, so broken
    recordings keep showing a relaxation verdict."""
    combo = contextlib.ExitStack()
    for name in ("flat_channels", "saturated_channels", "drifting_channels",
                 "out_of_range_channels", "pop_isolated_jumps"):
        combo.enter_context(patched(quality, name, always_false_channels))
    return combo


def blink_rejection_removed():
    """Blink indicator always empty: contamination reads 0 forever, the BLINK
    gate can never withhold, and a blink storm scores as clean relaxation."""
    def no_blinks(fp_env_uv, detect_uv=quality.BLINK_DETECT_UV):
        return np.zeros(np.shape(fp_env_uv), dtype=bool)
    combo = contextlib.ExitStack()
    combo.enter_context(patched(quality, "blink_indicator", no_blinks))
    combo.enter_context(patched(main, "blink_indicator", no_blinks))
    return combo


def calibration_threshold_inflated():
    """The fitted threshold silently shifted +1.5 uV above its calibrated value:
    the envelope of a relaxation plateau sits below thr_on for most hops, so the
    held-out detection rate collapses while the false-alarm side looks better
    than ever - the asymmetry the cohort checks exist to catch."""
    original = analyze.ThresholdCalibration.fit

    def shifted(pairs, **kwargs):
        cal = original(pairs, **kwargs)
        return dataclasses.replace(cal, threshold_uv=cal.threshold_uv + 1.5)
    return patched(analyze.ThresholdCalibration, "fit", staticmethod(shifted))


def mains_detector_blinded():
    """Line-to-flank ratio hard-wired to 0: no recording is ever flagged
    POWERLINE (engine and S03 detector both), so mains interference would ride
    through unannounced."""
    def blind(x_raw_uv, fs_hz, line_freqs_hz=filters.MAINS_LINE_FREQS_HZ):
        return 0.0
    combo = contextlib.ExitStack()
    combo.enter_context(patched(filters, "mains_line_ratio", blind))
    combo.enter_context(patched(main, "mains_line_ratio", blind))
    return combo


def drowsiness_gate_raised():
    """Drowsy ratio pushed to 1e9: theta dominance can never latch DROWSY, so a
    drowsy subject is scored as if awake - the E09 condition loses its flag."""
    return patched_config(drowsy_ratio=1e9)


MUTANTS = [
    ("M1", "band-pass widened: 13.9 Hz edge no longer rejected",
     bandpass_selectivity_widened),
    ("M2", "rolling-RMS window 2 s instead of 0.5 s", rms_window_wrong_length),
    ("M3", "engage dwell cut to one hop (0.125 s)", dwell_logic_bypassed),
    ("M4", "quality gates always pass (verdict never withheld)",
     quality_gates_always_pass),
    ("M5", "blink rejection removed (contamination always 0)",
     blink_rejection_removed),
    ("M6", "calibrated threshold silently +1.5 uV", calibration_threshold_inflated),
    ("M7", "mains detector blinded (ratio always 0)", mains_detector_blinded),
    ("M8", "drowsiness gate raised out of reach", drowsiness_gate_raised),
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
    print("EEG alpha-neurofeedback engine 15 - negative gate (each mutant breaks "
          "one safeguard)")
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
