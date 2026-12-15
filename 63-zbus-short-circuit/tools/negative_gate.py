"""Negative gate: main.py's checks must fail when any one safeguard breaks.

Each mutant patches exactly one safeguard - zero sequence equal to
positive, missing sqrt(3), c factor dropped to 1.0, cable resistance
ignored, AIC compared against the asymmetrical peak, kappa forced to 1,
asymmetric Zbus, SLG without the zero-sequence term - and re-runs the
full check list.  A mutant is CAUGHT only if at least one check FAILs; a
crash is reported separately and does not count.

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
import scfault.fault as fault_mod  # noqa: E402
import scfault.network as net_mod  # noqa: E402


@contextlib.contextmanager
def patched(target, name, value):
    original = getattr(target, name)
    setattr(target, name, value)
    try:
        yield original
    finally:
        setattr(target, name, original)


@contextlib.contextmanager
def patched_everywhere(name, value, targets=(net_mod, fault_mod, main)):
    with contextlib.ExitStack() as stack:
        for t in targets:
            if hasattr(t, name):
                stack.enter_context(patched(t, name, value))
        yield


def zero_seq_equals_positive():
    real = net_mod.build_sequence_zbus

    def bad():
        nets = real()
        nets[0] = (nets[1][0], nets[1][1].copy())
        return nets
    return patched_everywhere("build_sequence_zbus", bad)


def missing_sqrt3():
    real = fault_mod.three_phase

    def bad(zbus1, k, un=net_mod.UN, c=net_mod.C_MAX):
        return c * un / abs(zbus1[k, k])       # forgot sqrt(3)
    return patched_everywhere("three_phase", bad)


def c_factor_dropped():
    real = fault_mod.three_phase

    def bad(zbus1, k, un=net_mod.UN, c=1.0):
        return real(zbus1, k, un=un, c=c)
    return patched_everywhere("three_phase", bad)


def cable_resistance_ignored():
    real = net_mod.cable_impedance

    def bad(seq):
        z = real(seq)
        return complex(0.0, z.imag)
    return patched_everywhere("cable_impedance", bad)


def kappa_forced_to_one():
    def bad(ik, rx):
        return math.sqrt(2.0) * ik, 1.0
    return patched_everywhere("peak_asym", bad)


def zbus_asymmetric():
    real = net_mod.build_sequence_zbus

    def bad():
        nets = real()
        for seq in nets:
            names, z = nets[seq]
            z = z.copy()
            z[0, 1] *= 1.1
            nets[seq] = (names, z)
        return nets
    return patched_everywhere("build_sequence_zbus", bad)


def slg_without_zero_sequence():
    real = fault_mod.slg

    def bad(zbus1, zbus2, zbus0, k, un=net_mod.UN, c=net_mod.C_MAX):
        return real(zbus1, zbus2, zbus2, k, un=un, c=c)  # Z2 instead of Z0
    return patched_everywhere("slg", bad)


# AIC-vs-peak mutant needs main's peaks: wrap main.evaluate_breakers so the
# comparison runs on the asymmetrical peak values
def aic_vs_peak():
    real = main.evaluate_breakers

    def bad(faults, breakers):
        # wrong implementation: compare ip instead of I"k
        nets = main.build_sequence_zbus()
        names, z1 = nets[1]
        peaks = {}
        for k, name in enumerate(names):
            ik = main.three_phase(z1, k)
            peaks[name] = main.peak_asym(ik, main.rx_ratio(z1, k))[0]
        return real(peaks, breakers)
    return patched(main, "evaluate_breakers", bad)


MUTANTS = [
    ("M1", "zero sequence = positive sequence", zero_seq_equals_positive),
    ("M2", "missing sqrt(3) in 3ph fault", missing_sqrt3),
    ("M3", "c voltage factor dropped to 1.0", c_factor_dropped),
    ("M4", "cable resistance ignored (X only)", cable_resistance_ignored),
    ("M5", "AIC compared against asym peak ip", aic_vs_peak),
    ("M6", "kappa forced to 1", kappa_forced_to_one),
    ("M7", "Zbus made asymmetric", zbus_asymmetric),
    ("M8", "SLG without zero-sequence term", slg_without_zero_sequence),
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
    print("Short-circuit Zbus 63 - negative gate (each mutant breaks one "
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
