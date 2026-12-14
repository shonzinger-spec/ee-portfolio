"""Negative gate: main.py's checks must fail when any one safeguard breaks.

Each mutant patches exactly one model safeguard - the sqrt in the skin
depth, the sqrt(f) law of the conductor resistance, the DC-only
resistance, the loss tangent in G', the dB/Np unit in the transfer
function, the cable length in H, the sign of the attenuation, or the
FFT normalisation - and re-runs the full check list.  A mutant is CAUGHT
only if at least one check FAILs; a crash is reported separately and
does not count.

    python3 tools/negative_gate.py
"""

from __future__ import annotations

import cmath
import contextlib
import io
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import main  # noqa: E402
import coax.line as line_mod  # noqa: E402
import coax.pulse as pulse_mod  # noqa: E402
import coax.skin as skin_mod  # noqa: E402


@contextlib.contextmanager
def patched(target, name, value):
    original = getattr(target, name)
    setattr(target, name, value)
    try:
        yield original
    finally:
        setattr(target, name, original)


@contextlib.contextmanager
def patched_everywhere(name, value, targets=(skin_mod, line_mod, main)):
    """Patch a function name in every module that imported it."""
    with contextlib.ExitStack() as stack:
        for t in targets:
            if hasattr(t, name):
                stack.enter_context(patched(t, name, value))
        yield


def skin_depth_no_sqrt():
    """delta = rho/(omega*mu) (linear in 1/f instead of 1/sqrt(f)):
    K01/K02 fail."""
    def bad(f_hz, rho=skin_mod.RHO_CU, mu=skin_mod.MU_0):
        return rho / (2 * math.pi * f_hz * mu)
    return patched_everywhere("skin_depth", bad)


def resistance_linear_in_f():
    """R'(f) proportional to f instead of sqrt(f): K02's ratio becomes
    100 instead of 10."""
    real = skin_mod.conductor_R_per_m

    def bad(f_hz, a_m, rho=skin_mod.RHO_CU, mu=skin_mod.MU_0):
        d = skin_mod.skin_depth(f_hz, rho, mu)
        if d > a_m / 10.0:
            return real(1e3, a_m, rho, mu)
        return skin_mod.surface_resistance(f_hz, rho, mu) ** 2 / (
            2 * math.pi * a_m * skin_mod.surface_resistance(1e9, rho, mu))
    return patched_everywhere("conductor_R_per_m", bad)


def resistance_dc_only():
    """Skin effect ignored: R' = R_dc at every frequency: K02/K03 fail."""
    def bad(f_hz, a_m, rho=skin_mod.RHO_CU, mu=skin_mod.MU_0):
        return skin_mod.R_dc_per_m(a_m, rho)
    return patched_everywhere("conductor_R_per_m", bad)


def loss_tangent_dropped():
    """G' computed with tan_delta = 0: D01/T02 fail."""
    real = line_mod.Cable.G_per_m

    def bad(self, f_hz):
        return 0.0
    return patched(line_mod.Cable, "G_per_m", bad)


def transfer_dB_named_as_nepers():
    """H uses alpha in dB/m directly as Np/m (8.686x too much loss):
    P01 fails."""
    def bad(self, f_hz, length_m):
        g = self.gamma(f_hz)
        return cmath.exp(-complex(g.real * 8.685889638, g.imag) * length_m)
    return patched(line_mod.Cable, "H", bad)


def length_not_applied():
    """H ignores the cable length (l=0): P01/P02/P03 fail."""
    def bad(self, f_hz, length_m):
        return self.gamma(f_hz) * 0 + 1.0 + 0j
    return patched(line_mod.Cable, "H", bad)


def attenuation_sign_flipped():
    """H = exp(+gamma*l): the cable amplifies - P01 fails."""
    def bad(self, f_hz, length_m):
        return cmath.exp(self.gamma(f_hz) * length_m)
    return patched(line_mod.Cable, "H", bad)


def fft_normalisation_broken():
    """irfft output scaled by N: pulse amplitudes wrong - P02/P03 fail."""
    real = pulse_mod.propagate

    def bad(y_in, fs_hz, cable, length_m):
        return real(y_in, fs_hz, cable, length_m) * len(y_in)
    return patched_everywhere("propagate", bad,
                              targets=(pulse_mod, main))


MUTANTS = [
    ("M1", "skin depth without sqrt", skin_depth_no_sqrt),
    ("M2", "R'(f) linear in f, not sqrt(f)", resistance_linear_in_f),
    ("M3", "skin effect ignored (DC only)", resistance_dc_only),
    ("M4", "loss tangent dropped from G'", loss_tangent_dropped),
    ("M5", "dB/m used as Np/m in H", transfer_dB_named_as_nepers),
    ("M6", "cable length not applied in H", length_not_applied),
    ("M7", "attenuation sign flipped (gain)", attenuation_sign_flipped),
    ("M8", "FFT normalisation broken", fft_normalisation_broken),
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
    print("Coax skin-effect line 87 - negative gate (each mutant breaks "
          "one safeguard)")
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
            print(f"  {mutant_id:<4s} {description:<38s} {'CRASHED':<11s} "
                  f"{crash}")
            continue
        verdict = "caught" if failed else "NOT CAUGHT"
        caught += bool(failed)
        print(f"  {mutant_id:<4s} {description:<38s} {verdict:<11s} "
              f"failing: {', '.join(failed) if failed else '-'}")
    print(f"\n{caught}/{len(MUTANTS)} mutants caught")
    return 0 if caught == len(MUTANTS) else 1


if __name__ == "__main__":
    sys.exit(main_gate())
