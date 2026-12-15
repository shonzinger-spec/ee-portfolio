"""Negative gate: main.py's checks must fail when any one safeguard breaks.

Each mutant patches exactly one safeguard - Foster stage dropped, expm
update sign-flipped, DC gain (sum R) scaled, Vce tempco negated, Rds(on)
tempco dropped, switching loss missing Vdc, profile frozen at v_max,
current missing the 1.5 factor, loss evaluated at ambient instead of T_j,
Euler with a huge step instead of expm - and re-runs the full check list.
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
from scipy.linalg import expm

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import main  # noqa: E402
import thermal.model as model_mod  # noqa: E402


@contextlib.contextmanager
def patched(target, name, value):
    original = getattr(target, name)
    setattr(target, name, value)
    try:
        yield original
    finally:
        setattr(target, name, original)


@contextlib.contextmanager
def patched_everywhere(name, value, targets=(model_mod, main)):
    with contextlib.ExitStack() as stack:
        for t in targets:
            if hasattr(t, name):
                stack.enter_context(patched(t, name, value))
        yield


def stage_dropped():
    real = model_mod.Params

    def factory(**kw):
        kw = dict(kw)
        r = kw.get("r_foster", real().r_foster)
        c = kw.get("c_foster", real().c_foster)
        if len(r) > 1:
            kw["r_foster"] = r[:-1]
            kw["c_foster"] = c[:-1]
        return real(**kw)
    return patched(main, "Params", factory)


def expm_sign_flipped():
    real = model_mod.step_response_exact
    real_sim = model_mod.simulate_profile

    def bad_step(p, power, t_end=None):
        ts, xs = real(p, power, t_end=t_end)
        return ts, -xs                      # wrong sign

    def bad_sim(p):
        s = real_sim(p)
        s = dict(s)
        s["t_j"] = 2 * p.t_amb - s["t_j"]
        return s
    return patched_everywhere("step_response_exact", bad_step), \
        patched_everywhere("simulate_profile", bad_sim)


def dc_gain_scaled():
    real = model_mod.foster_matrices

    def bad(r, c):
        a, b = real(r, c)
        return a, b * 2.0                   # R_th doubled
    return patched_everywhere("foster_matrices", bad)


def vce_tempco_negated():
    real = model_mod.v_ce

    def bad(t_j, i_rms, v0=model_mod.V0, a_t=-model_mod.A_T):
        return real(t_j, i_rms, v0=v0, a_t=a_t)   # default-arg safe
    return patched_everywhere("v_ce", bad)


def rdson_tempco_dropped():
    real = model_mod.r_ds_on

    def bad(t_j, r25=model_mod.R25, b_t=0.0):
        return real(t_j, r25=r25, b_t=b_t)
    return patched_everywhere("r_ds_on", bad)


def switching_missing_vdc():
    real = model_mod.p_sw

    def bad(t_j, i_pk, vdc=model_mod.VDC, f_sw=model_mod.F_SW,
            k_sw=model_mod.K_SW, c_t=model_mod.C_T):
        return real(t_j, i_pk, vdc=1.0, f_sw=f_sw, k_sw=k_sw, c_t=c_t)
    return patched_everywhere("p_sw", bad)


def profile_frozen():
    real = model_mod.acceleration_profile

    def bad(p):
        t, v, f, pm = real(p)
        v = np.full_like(v, p.v_max)
        return t, v, f, v * 0 + pm.max()
    return patched_everywhere("acceleration_profile", bad)


def current_missing_1p5():
    real = model_mod.phase_current

    def bad(p_mech, vdc=model_mod.VDC, m_mod=model_mod.M_MOD):
        return np.maximum(p_mech, 0.0) / (vdc * m_mod)   # no 1.5
    return patched_everywhere("phase_current", bad)


def loss_at_ambient():
    real = model_mod.simulate_profile

    def bad(p):
        s = dict(real(p))
        # recompute losses at ambient instead of T_j would need internals;
        # emulate by scaling p_loss to its 25 C-equivalent (T=amb => dT=15)
        s["p_loss"] = s["p_loss"] * 0.5
        return s
    return patched_everywhere("simulate_profile", bad)


def switching_tempco_dropped():
    real = model_mod.p_sw

    def bad(t_j, i_pk, vdc=model_mod.VDC, f_sw=model_mod.F_SW,
            k_sw=model_mod.K_SW, c_t=0.0):
        return real(t_j, i_pk, vdc=vdc, f_sw=f_sw, k_sw=k_sw, c_t=c_t)
    return patched_everywhere("p_sw", bad)


def euler_huge_step():
    real = model_mod.step_response_exact

    def bad(p, power, t_end=None):
        a, b = model_mod.foster_matrices(p.r_foster, p.c_foster)
        n = int(round((t_end if t_end is not None else p.t_total) / p.dt))
        x = np.zeros(len(a))
        ts = [0.0]
        xs = [x.copy()]
        dt_big = 10.0 * p.dt               # Euler, unstable-ish
        for _ in range(n):
            x = x + dt_big * (a @ x + b * power)
            xs.append(x.copy())
            ts.append(ts[-1] + p.dt)
        return np.array(ts), np.array(xs)
    return patched_everywhere("step_response_exact", bad)


MUTANTS = [
    ("M1", "last Foster stage dropped", stage_dropped),
    ("M2", "expm update sign flipped", expm_sign_flipped),
    ("M3", "DC gain (sum R) doubled", dc_gain_scaled),
    ("M4", "Vce tempco negated", vce_tempco_negated),
    ("M5", "Rds(on) tempco dropped", rdson_tempco_dropped),
    ("M6", "switching loss missing Vdc", switching_missing_vdc),
    ("M7", "profile frozen at v_max", profile_frozen),
    ("M8", "current missing 1.5 factor", current_missing_1p5),
    ("M9", "losses halved (T-feedback ignored)", loss_at_ambient),
    ("M10", "Euler 10x step instead of expm", euler_huge_step),
    ("M11", "switching tempco dropped", switching_tempco_dropped),
]


def run_mutant(factory):
    mk = factory()
    if isinstance(mk, tuple):
        @contextlib.contextmanager
        def combo(mk=mk):
            with contextlib.ExitStack() as st:
                for m in mk:
                    st.enter_context(m)
                yield
        mk = combo()
    buffer = io.StringIO()
    try:
        with mk, contextlib.redirect_stdout(buffer):
            results, _metrics, _ok = main.run_checks(make_plots=False)
    except Exception as exc:  # noqa: BLE001 - a crash IS a result here
        return None, f"{type(exc).__name__}: {exc}"
    return [cid for cid, ok in results if not ok], None


def main_gate():
    print("SiC Foster thermal 55 - negative gate (each mutant breaks one "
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
