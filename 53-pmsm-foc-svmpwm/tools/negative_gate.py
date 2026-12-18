"""Negative gate: main.py's checks must fail when any one safeguard breaks.

Each mutant patches exactly one safeguard - Park sign flip, Clarke
factor, SVPWM t1/t2 swap, anti-windup removed, voltage limit absurdly
low, torque missing psi_f, i_d ref off zero, Euler instead of RK4, load
never applied, back-EMF sign flip - and re-runs the full check list.
A mutant is CAUGHT only if at least one check FAILs; a crash is reported
separately and does not count.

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
import foc  # noqa: E402
import foc.model as model_mod  # noqa: E402

PKG_TARGETS = (model_mod, main, foc)


@contextlib.contextmanager
def patched(target, name, value):
    original = getattr(target, name)
    setattr(target, name, value)
    try:
        yield original
    finally:
        setattr(target, name, original)


@contextlib.contextmanager
def patched_everywhere(name, value, targets=PKG_TARGETS):
    with contextlib.ExitStack() as stack:
        for t in targets:
            if hasattr(t, name):
                stack.enter_context(patched(t, name, value))
        yield


def park_sign_flipped():
    def bad(va, vb, theta):
        vd = va * np.cos(theta) - vb * np.sin(theta)
        vq = va * np.sin(theta) + vb * np.cos(theta)   # wrong signs
        return vd, vq
    return patched_everywhere("park", bad)


def clarke_factor_wrong():
    real = model_mod.clarke

    def bad(ia, ib, ic):
        va, vb = real(ia, ib, ic)
        return va / 2.0, vb / 2.0
    return patched_everywhere("clarke", bad)


def svpwm_t1_t2_swapped():
    real = model_mod.svpwm_duties

    def bad(vd, vq, theta_e, vdc):
        # swap the two active-vector times by reflecting phi
        va, vb = model_mod.inverse_park(vd, vq, theta_e)
        v_ang = np.arctan2(vb, va) % (2 * np.pi)
        sector = min(int(v_ang // (np.pi / 3.0)) + 1, 6)
        phi = v_ang - (sector - 1) * np.pi / 3.0
        return real(vd, vq, theta_e + (np.pi / 3.0 - 2 * phi), vdc)
    return patched_everywhere("svpwm_duties", bad)


def anti_windup_removed():
    def bad(e, x_int, kp, ki, dt, u_min, u_max):
        u = kp * e + ki * x_int
        return float(np.clip(u, u_min, u_max)), x_int + e * dt
    return patched_everywhere("pi_step", bad)


def voltage_limit_absurd():
    real = model_mod.Params

    def factory(**kw):
        kw = dict(kw)
        kw["v_max"] = 1.0
        return real(**kw)
    return patched(main, "Params", factory)


def torque_missing_psi():
    real = model_mod.torque_em

    def bad(p, psi_f, ld, lq, i_d, i_q):
        return real(p, 0.0, ld, lq, i_d, i_q)
    return patched_everywhere("torque_em", bad)


def id_ref_off_zero():
    real = model_mod.Params

    def factory(**kw):
        kw = dict(kw)
        kw["i_d_ref"] = 5.0
        return real(**kw)
    return patched(main, "Params", factory)


def euler_instead_of_rk4():
    def bad(f, x, dt, *args):
        return x + 10 * dt * f(x, *args)     # coarse Euler: inaccurate
    return patched_everywhere("rk4_step", bad)


def load_never_applied():
    real = model_mod.Params

    def factory(**kw):
        kw = dict(kw)
        kw["t_load_mag"] = 0.0
        return real(**kw)
    return patched(main, "Params", factory)


def back_emf_sign_flipped():
    real = model_mod.electrical_rhs

    def bad(p, i_d, i_q, w_m, v_d, v_q):
        di_d, di_q = real(p, i_d, i_q, w_m, v_d, v_q)
        w_e = p.p * w_m
        di_q2 = (v_q - p.rs * i_q + w_e * (p.ld * i_d + p.psi_f)) / p.lq
        return di_d, di_q2
    return patched_everywhere("electrical_rhs", bad)


MUTANTS = [
    ("M1", "Park rotation signs flipped", park_sign_flipped),
    ("M2", "Clarke factor halved", clarke_factor_wrong),
    ("M3", "SVPWM active-vector times swapped", svpwm_t1_t2_swapped),
    ("M4", "anti-windup removed", anti_windup_removed),
    ("M5", "voltage circle limit set to 1 V", voltage_limit_absurd),
    ("M6", "torque missing psi_f", torque_missing_psi),
    ("M7", "i_d ref = 5 A instead of 0", id_ref_off_zero),
    ("M8", "Euler instead of RK4", euler_instead_of_rk4),
    ("M9", "load torque never applied", load_never_applied),
    ("M10", "back-EMF sign flipped", back_emf_sign_flipped),
]


def run_mutant(factory):
    mk = factory()
    buffer = io.StringIO()
    try:
        with mk, contextlib.redirect_stdout(buffer):
            results, _metrics, _ok = main.run_checks(make_plots=False)
    except Exception as exc:  # noqa: BLE001 - a crash IS a result here
        return None, f"{type(exc).__name__}: {exc}"
    return [cid for cid, ok in results if not ok], None


def main_gate():
    print("PMSM FOC 53 - negative gate (each mutant breaks one safeguard)")
    baseline, crash = run_mutant(contextlib.nullcontext)
    if crash or baseline:
        print(f"baseline: {'crashed: ' + crash if crash else 'FAILING '
              + ', '.join(baseline)}")
        return 1
    print("baseline: all checks pass")
    caught = 0
    for mutant_id, description, factory in MUTANTS:
        failed, crash = run_mutant(factory)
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
