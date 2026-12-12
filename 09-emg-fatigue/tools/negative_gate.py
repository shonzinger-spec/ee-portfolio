"""Negative gate: main.py's checks must fail when any one safeguard is broken.

Each mutant patches the package to disable one safeguard (the mains notches, the artefact
mask, the channel-quality gate, the slope estimator, the MNF/MDF tracker, the inter-channel
agreement check, the SNR gate or the calibration), runs the full check list, and is caught
only if at least one check FAILs. A crash is reported separately and does not count as
caught: it shows the mutant broke the code, not that a check noticed the error.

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
from emg_fatigue import filters, metrics, spectral  # noqa: E402
from emg_fatigue import analyze  # noqa: E402


@contextlib.contextmanager
def patched(target, name, value):
    original = getattr(target, name)
    setattr(target, name, value)
    try:
        yield original
    finally:
        setattr(target, name, original)


def patched_config(name, value):
    """New AnalysisConfig instances get `name` forced to `value` unless the caller passes it.

    analyze_fatigue builds its default config through analyze.AnalysisConfig; a frozen
    dataclass's field default cannot be changed after the class is created, so the class
    name itself is wrapped. Explicitly passed values (the invalid-configuration checks)
    are left alone.
    """
    original = analyze.AnalysisConfig

    def make_config(*args, **kwargs):
        kwargs.setdefault(name, value)
        return original(*args, **kwargs)
    return patched(analyze, "AnalysisConfig", make_config)


def line_filter_off():
    """Mains notches removed from the analysis chain: 50/60 Hz content reaches the moments."""
    return patched_config("notch", False)


def artefact_mask_never_fires():
    """Artefact mask always empty: taps and bursts stay inside the STFT windows."""
    return patched(filters, "artefact_mask",
                   lambda x_pre_uv, fs_hz, suppress_samples=None:
                   np.zeros(np.shape(x_pre_uv), dtype=bool))


def channel_quality_gate_disarmed():
    """Detachment and dropout thresholds removed: broken channels stay in the consensus."""
    combos = contextlib.ExitStack()
    combos.enter_context(patched(filters, "DETACH_PP_UV", 1e9))
    combos.enter_context(patched(filters, "DROPOUT_RMS_UV", 0.0))
    combos.enter_context(patched(filters, "DETACH_RMS_RATIO", 1e9))
    return combos


def slope_estimator_is_least_squares():
    """Theil-Sen replaced by ordinary least squares: two corrupted windows drag the trend."""
    def ols_slope(x, y):
        slope, intercept = np.polyfit(np.asarray(x, float), np.asarray(y, float), 1)
        return float(slope), float(intercept)
    return patched(metrics, "theil_sen_slope", ols_slope)


def tracker_halves_the_drift():
    """MNF/MDF trajectories compressed toward their mean: the tracker reports half the
    spectral drift, so every fatigue index is half the true one."""
    original = spectral.window_mnf_mdf

    def halved(x_uv, fs_hz, config):
        times, mnf, mdf = original(x_uv, fs_hz, config)
        mnf_h = np.mean(mnf) + 0.5 * (mnf - np.mean(mnf))
        mdf_h = np.mean(mdf) + 0.5 * (mdf - np.mean(mdf))
        return times, mnf_h, mdf_h
    return patched(spectral, "window_mnf_mdf", halved)


def agreement_check_removed():
    """Array consensus always accepted: disagreeing channels can no longer withhold.

    The tolerance goes to its maximum (2x the median index), so every channel counts
    as agreeing and the LOW_AGREEMENT withholding can never fire. Lowering
    min_agree_frac instead would NOT disable the gate for the E12 scenario, whose
    agreement is exactly 0.0 - the comparison 0.0 < threshold still fires.
    """
    return patched_config("agree_tol_frac", 2.0)


def snr_gate_removed():
    """SNR thresholds at ~0 dB: every recording passes, however noisy."""
    combos = contextlib.ExitStack()
    combos.enter_context(patched_config("snr_min_db", 1e-6))
    combos.enter_context(patched_config("snr_flag_db", 1e-5))
    return combos


def calibration_sign_flipped():
    """Equation (32) applied with the wrong sign: every calibrated index goes negative."""
    original = analyze.FatigueCalibration.estimate

    def flipped(self, raw_index):
        return float(-self.slope * raw_index + self.intercept)
    combo = contextlib.ExitStack()
    combo.enter_context(patched(analyze.FatigueCalibration, "estimate", flipped))
    return combo


MUTANTS = [
    ("M1", "mains notches removed from the chain", line_filter_off),
    ("M2", "artefact mask never fires", artefact_mask_never_fires),
    ("M3", "channel-quality gate disarmed", channel_quality_gate_disarmed),
    ("M4", "slope estimator is least squares, not Theil-Sen", slope_estimator_is_least_squares),
    ("M5", "MNF/MDF tracker halves the drift", tracker_halves_the_drift),
    ("M6", "inter-channel agreement check removed", agreement_check_removed),
    ("M7", "SNR gate removed (reading always shown)", snr_gate_removed),
    ("M8", "calibration sign flipped", calibration_sign_flipped),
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
    print("EMG muscle-fatigue monitor 09 - negative gate (each mutant breaks one safeguard)")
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
