"""Negative gate: main.py's checks must fail when any one safeguard breaks.

Each mutant patches exactly one safeguard - the even/odd impedance
split, the S31/S41 combination, the dispersion in theta, the mode
decomposition of S21, the directivity power ratio, the insertion-loss
power law, the coupling formula, or the frequency dispersion - and
re-runs the full check list.  A mutant is CAUGHT only if at least one
check FAILs; a crash is reported separately and does not count.

    python3 tools/negative_gate.py
"""

from __future__ import annotations

import contextlib
import io
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import main  # noqa: E402
import coupler.coupler as coupler_mod  # noqa: E402
import coupler.microstrip as ms_mod  # noqa: E402


@contextlib.contextmanager
def patched(target, name, value):
    original = getattr(target, name)
    setattr(target, name, value)
    try:
        yield original
    finally:
        setattr(target, name, original)


@contextlib.contextmanager
def patched_everywhere(name, value, targets=(ms_mod, coupler_mod, main)):
    with contextlib.ExitStack() as stack:
        for t in targets:
            if hasattr(t, name):
                stack.enter_context(patched(t, name, value))
        yield


def even_odd_swapped():
    """Z0e and Z0o exchanged: coupling sign flips, C01 fails."""
    def bad(self):
        from coupler.microstrip import C_LIGHT, eps_eff_f
        self.z0e = self.z0 * math.sqrt((1 - self.coupling)
                                       / (1 + self.coupling))
        self.z0o = self.z0 * math.sqrt((1 + self.coupling)
                                       / (1 - self.coupling))
        if self.length_m == 0.0:
            ee = eps_eff_f(5e9, self.w_m, self.h_m, self.eps_r, self.h_m)
            self.length_m = C_LIGHT / (4 * 5e9 * math.sqrt(ee))
    return patched(coupler_mod.Coupler, "__post_init__", bad)


def s31_s41_swapped():
    """The isolated/coupled port combination swapped: C01/D01 fail."""
    real = coupler_mod.Coupler.s

    def bad(self, f_hz):
        s = real(self, f_hz)
        s["S31"], s["S41"] = s["S41"], s["S31"]
        return s
    return patched(coupler_mod.Coupler, "s", bad)


def dispersion_dropped_from_theta():
    """theta computed with vacuum permittivity (no sqrt(ee)): F01/C01
    fail."""
    def bad(self, f_hz):
        return 2 * math.pi * f_hz * self.length_m / coupler_mod.C_LIGHT
    return patched(coupler_mod.Coupler, "theta", bad)


def modes_ignored_in_s21():
    """S21 = plain line transmission e^{-j theta}, ignoring the mode
    split: C01/C02 fail."""
    def bad(self, f_hz):
        th = self.theta(f_hz)
        s11e, s21e = self._mode_s(self.z0e, th)
        s11o, s21o = self._mode_s(self.z0o, th)
        return {"S11": (s11e + s11o) / 2,
                "S21": complex(math.cos(th), -math.sin(th)),
                "S31": (s21e - s21o) / 2,
                "S41": (s11e - s11o) / 2}
    return patched(coupler_mod.Coupler, "s", bad)


def directivity_inverted():
    """Directivity computed as isolated/coupled (inverted): D01 fails."""
    def bad(self, f_hz):
        s = self.s(f_hz)
        p_c, p_i = abs(s["S41"]) ** 2, abs(s["S31"]) ** 2
        if p_c <= 0 or p_i <= 0:
            return -120.0
        return 10 * math.log10(p_i / p_c)
    return patched(coupler_mod.Coupler, "directivity_db", bad)


def insertion_loss_from_coupled_port():
    """IL computed from |S41| (coupled port) instead of |S21| (through):
    I01 fails."""
    def bad(self, f_hz):
        s = self.s(f_hz)
        return -10 * math.log10(max(abs(s["S41"]) ** 2, 1e-30))
    return patched(coupler_mod.Coupler, "insertion_loss_db", bad)


def coupling_formula_wrong():
    """C = (Z0e-Z0o)/Z0 instead of /(Z0e+Z0o): C01 fails."""
    def bad(self):
        self.z0e = self.z0 * math.sqrt(1 + 2 * self.coupling)
        self.z0o = self.z0 * math.sqrt(1 - 2 * self.coupling)
        if self.length_m == 0.0:
            from coupler.microstrip import C_LIGHT, eps_eff_f
            ee = eps_eff_f(5e9, self.w_m, self.h_m, self.eps_r, self.h_m)
            self.length_m = C_LIGHT / (4 * 5e9 * math.sqrt(ee))
    return patched(coupler_mod.Coupler, "__post_init__", bad)


def frequency_dispersion_disabled():
    """eps_eff_f is flat in f: G02 fails."""
    def bad(f_hz, w_m, h_m, eps_r, h_m_ref=0.635e-3):
        return ms_mod.eps_eff(w_m, h_m, eps_r)
    return patched_everywhere("eps_eff_f", bad)


MUTANTS = [
    ("M1", "Z0e/Z0o swapped", even_odd_swapped),
    ("M2", "S31/S41 ports swapped", s31_s41_swapped),
    ("M3", "dispersion dropped from theta", dispersion_dropped_from_theta),
    ("M4", "mode split ignored in S21", modes_ignored_in_s21),
    ("M5", "directivity inverted", directivity_inverted),
    ("M6", "IL from coupled port", insertion_loss_from_coupled_port),
    ("M7", "coupling formula wrong", coupling_formula_wrong),
    ("M8", "frequency dispersion disabled", frequency_dispersion_disabled),
]


def run_mutant(make_patch):
    buffer = io.StringIO()
    try:
        # rebuild the coupler inside the patch so __post_init__ mutants apply
        with make_patch():
            fresh = coupler_mod.Coupler(z0=50.0, coupling=0.3162)
            with patched(main, "C", fresh), \
                    contextlib.redirect_stdout(buffer):
                results, _metrics, _ok = main.run_checks(make_plots=False)
    except Exception as exc:  # noqa: BLE001 - a crash IS a result here
        return None, f"{type(exc).__name__}: {exc}"
    return [cid for cid, ok in results if not ok], None


def main_gate():
    print("Microstrip coupler 83 - negative gate (each mutant breaks one "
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
