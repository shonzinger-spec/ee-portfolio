"""Negative gate: main.py's checks must fail when any one safeguard breaks.

Each mutant patches exactly one safeguard - the dN^0.8 term of the
plasma index formula, the phase-shift sign, the loss/phase mix-up, the
bias phase, the carrier-lifetime low-pass, the chirp frequency factor,
the RF modulation-depth source, or the shifter length - and re-runs the
full check list.  A mutant is CAUGHT only if at least one check FAILs;
a crash is reported separately and does not count.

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
import photonics.mzi as mzi_mod  # noqa: E402
import photonics.plasma as plasma_mod  # noqa: E402


@contextlib.contextmanager
def patched(target, name, value):
    original = getattr(target, name)
    setattr(target, name, value)
    try:
        yield original
    finally:
        setattr(target, name, original)


@contextlib.contextmanager
def patched_everywhere(name, value, targets=(plasma_mod, mzi_mod, main)):
    with contextlib.ExitStack() as stack:
        for t in targets:
            if hasattr(t, name):
                stack.enter_context(patched(t, name, value))
        yield


def dn_power_law_dropped():
    """dn keeps only the linear 8.8e-22*dN term: C01 fails."""
    def bad(d):
        d = float(d)
        a = abs(d)
        return -math.copysign(8.8e-22 * a, d) if d else 0.0
    return patched_everywhere("delta_n", bad)


def phase_shift_sign_flipped():
    """phase_shift returns +k0*dn*L: C02/M01 fail."""
    def bad(self, V):
        return -plasma_mod.K0 * plasma_mod.delta_n(self.delta_N(V)) \
            * self.L_m
    return patched(mzi_mod.MZI, "phase_shift", bad)


def loss_uses_index_change():
    """loss_db computed from dn instead of dalpha: C03/M03 fail."""
    def bad(self, V):
        return 4.343 * abs(plasma_mod.delta_n(self.delta_N(V))) \
            * (self.L_m * 100.0)
    return patched(mzi_mod.MZI, "loss_db", bad)


def bias_phase_ignored():
    """field() drops the quadrature bias: M01 fails."""
    real = mzi_mod.MZI.field

    def bad(self, V, E_in=1.0 + 0j):
        phi = self.phase_shift(V)
        a = math.exp(-self.loss_db(V) / (2 * 8.685889638))
        import cmath
        return 0.5 * E_in * (cmath.exp(1j * phi) * a + 1.0)
    return patched(mzi_mod.MZI, "field", bad)


def carrier_lifetime_ignored():
    """carrier_filter is flat (tau = 0): D01/D02 fail."""
    def bad(self, f_hz):
        return np.ones_like(np.asarray(f_hz), dtype=complex)
    return patched(mzi_mod.MZI, "carrier_filter", bad)


def chirp_frequency_factor_wrong():
    """dw = -dphi instead of -dphi/2: CH01 fails."""
    def bad(phi, p, dt):
        dphi = np.gradient(phi, dt)
        dlnp = np.gradient(np.log(np.maximum(p, 1e-30)), dt)
        mask = np.abs(dlnp) > 1e-9
        vals = -2.0 * (-dphi[mask]) / dlnp[mask]
        return float(np.median(vals))
    return patched_everywhere("chirp_factor", bad,
                              targets=(mzi_mod, main))


def rf_depth_measured_on_voltage():
    """rf_response returns the modulation depth of the drive voltage
    (constant across frequency) instead of the output power: D01/D02
    fail."""
    real = mzi_mod.MZI.rf_response

    def bad(self, f_rf, V_bias, V_rf, n=4096):
        fs = max(64 * f_rf, 1e6)
        t = np.arange(n) / fs
        v = V_bias + V_rf * np.sin(2 * math.pi * f_rf * t)
        return mzi_mod.modulation_depth(v), float(np.abs(v).mean())
    return patched(mzi_mod.MZI, "rf_response", bad)


def shifter_length_dropped():
    """phase_shift omits the arm length L: C02/X01 fail."""
    def bad(self, V):
        return plasma_mod.K0 * plasma_mod.delta_n(self.delta_N(V))
    return patched(mzi_mod.MZI, "phase_shift", bad)


MUTANTS = [
    ("M1", "dN^0.8 term dropped from dn", dn_power_law_dropped),
    ("M2", "phase-shift sign flipped", phase_shift_sign_flipped),
    ("M3", "loss computed from dn, not dalpha", loss_uses_index_change),
    ("M4", "quadrature bias ignored", bias_phase_ignored),
    ("M5", "carrier lifetime low-pass removed", carrier_lifetime_ignored),
    ("M6", "chirp frequency factor wrong", chirp_frequency_factor_wrong),
    ("M7", "RF depth measured on voltage", rf_depth_measured_on_voltage),
    ("M8", "shifter length dropped from phase", shifter_length_dropped),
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
    print("SiPh MZI modulator 85 - negative gate (each mutant breaks one "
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
