"""Negative gate: main.py's checks must fail when any one safeguard breaks.

Each mutant patches exactly one safeguard - no peak interpolation, THD
on the wrong denominator, widened voltage/frequency limits, the
per-harmonic limit dropped, plain-mean RMS, unwindowed harmonic bins,
or DC measured as a plain mean - and re-runs the full check list.  A
mutant is CAUGHT only if at least one check FAILs; a crash is reported
separately and does not count.

    python3 tools/negative_gate.py
"""

from __future__ import annotations

import contextlib
import io
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import main  # noqa: E402
import power704.dft as dft_mod  # noqa: E402
import power704.limits as lim_mod  # noqa: E402
import power704.waveform as wave_mod  # noqa: E402


@contextlib.contextmanager
def patched(target, name, value):
    original = getattr(target, name)
    setattr(target, name, value)
    try:
        yield original
    finally:
        setattr(target, name, original)


@contextlib.contextmanager
def patched_everywhere(name, value, targets=(dft_mod, wave_mod, lim_mod,
                                              main)):
    with contextlib.ExitStack() as stack:
        for t in targets:
            if hasattr(t, name):
                stack.enter_context(patched(t, name, value))
        yield


def no_peak_interpolation():
    def bad(x, fs, f_lo=300.0, f_hi=900.0):
        freqs, mag = dft_mod.spectrum(x, fs)
        band = (freqs >= f_lo) & (freqs <= f_hi)
        return float(freqs[band][int(np.argmax(mag[band]))])
    return patched_everywhere("estimate_frequency", bad)


def thd_wrong_denominator():
    def bad(x, fs, f0):
        v = dft_mod.harmonic_amplitudes(x, fs, f0)
        return float(math.sqrt(np.sum(v[1:] ** 2)) / v[-1])
    return patched_everywhere("thd", bad)


def voltage_limits_widened():
    wide = dict(lim_mod.LIMITS, vrms_min=100.0, vrms_max=130.0)
    return patched_everywhere("LIMITS", wide, targets=(lim_mod, main))


def single_harmonic_limit_dropped():
    real = lim_mod.evaluate

    def bad(vrms, freq, thd, dc, harmonics, lim=lim_mod.LIMITS):
        r = real(vrms, freq, thd, dc, harmonics, lim)
        r.violations = [v for v in r.violations if "harmonic" not in v]
        return r
    return patched_everywhere("evaluate", bad)


def frequency_limits_widened():
    wide = dict(lim_mod.LIMITS, freq_min=300.0, freq_max=900.0)
    return patched_everywhere("LIMITS", wide, targets=(lim_mod, main))


def plain_mean_rms():
    def bad(x):
        return float(np.mean(np.abs(x)))
    return patched_everywhere("vrms", bad, targets=(wave_mod, main))


def unwindowed_harmonic_bins():
    def bad(x, fs, f0, n_harmonics=dft_mod.N_HARMONICS):
        n = len(x)
        t = np.arange(n) / fs
        out = np.zeros(n_harmonics)
        for k in range(1, n_harmonics + 1):
            c = np.exp(-2j * np.pi * k * f0 * t)
            out[k - 1] = math.sqrt(2.0) * abs(np.dot(x, c)) / n
        return out
    return patched_everywhere("harmonic_amplitudes", bad)


def dc_plain_mean():
    def bad(x):
        return float(np.mean(x))
    return patched_everywhere("dc_component", bad)


MUTANTS = [
    ("M1", "no parabolic peak interpolation", no_peak_interpolation),
    ("M2", "THD on wrong denominator", thd_wrong_denominator),
    ("M3", "voltage limits widened", voltage_limits_widened),
    ("M4", "per-harmonic limit dropped", single_harmonic_limit_dropped),
    ("M5", "frequency band widened", frequency_limits_widened),
    ("M6", "plain-mean 'RMS'", plain_mean_rms),
    ("M7", "unwindowed harmonic bins", unwindowed_harmonic_bins),
    ("M8", "DC as plain mean (leaky)", dc_plain_mean),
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
    print("MIL-STD-704F-style profiler 73 - negative gate (each mutant "
          "breaks one safeguard)")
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
