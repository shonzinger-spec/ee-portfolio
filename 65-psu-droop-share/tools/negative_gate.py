"""Negative gate: main.py's checks must fail when any one safeguard breaks.

Each mutant patches exactly one safeguard - droop sign, zero droop,
inductor equation sign, tiny bus capacitance, no load step, unplug not
disconnecting, droop on the wrong current, bus equation sign - and
re-runs the full check list.  A mutant is CAUGHT only if at least one
check FAILs; a crash is reported separately and does not count.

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
import droop.model as model_mod  # noqa: E402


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


def droop_sign_flipped():
    real = model_mod.simulate

    def bad(p, remove_psu=True):
        import droop.model as mm
        orig_m = p.m
        p2 = mm.Params(**{**p.__dict__, "m": -orig_m})
        return real(p2, remove_psu)
    return patched_everywhere("simulate", bad)


def zero_droop():
    real = model_mod.simulate

    def bad(p, remove_psu=True):
        import droop.model as mm
        p2 = mm.Params(**{**p.__dict__, "m": 0.0})
        return real(p2, remove_psu)
    return patched_everywhere("simulate", bad)


def inductor_sign_flipped():
    src = open(model_mod.__file__).read()
    assert "di = (v_cmd - r_o * cur - v) / p.l" in src
    # patch by wrapping: flip sign of the whole derivative via dt sign is
    # fragile; instead patch Params.l negative
    real = model_mod.simulate

    def bad(p, remove_psu=True):
        import droop.model as mm
        p2 = mm.Params(**{**p.__dict__, "l": -p.l})
        return real(p2, remove_psu)
    return patched_everywhere("simulate", bad)


def tiny_capacitance():
    real = model_mod.simulate

    def bad(p, remove_psu=True):
        import droop.model as mm
        p2 = mm.Params(**{**p.__dict__, "c": 2e-6})
        return real(p2, remove_psu)
    return patched_everywhere("simulate", bad)


def no_load_step():
    def bad(p, t):
        return np.full_like(np.asarray(t, dtype=float), p.i_load0)
    return patched_everywhere("load_profile", bad)


def unplug_not_disconnecting():
    real = model_mod.simulate

    def bad(p, remove_psu=True):
        return real(p, remove_psu=False)
    return patched_everywhere("simulate", bad)


def droop_on_neighbor_current():
    real = model_mod.simulate

    def bad(p, remove_psu=True):
        import numpy as np
        import droop.model as mm
        r_o = p.r_o_arr()
        n_steps = int(round(p.t_end / p.dt))
        t = np.arange(n_steps + 1) * p.dt
        il = mm.load_profile(p, t)
        V = np.zeros(n_steps + 1)
        I = np.zeros((n_steps + 1, p.n))
        s = np.concatenate([[p.v0], np.full(p.n, p.i_load0 / p.n)])

        def f(st, i_load, active):
            v = st[0]
            cur = st[1:]
            v_cmd = p.v0 - p.m * np.roll(cur, 1)   # wrong: neighbor current
            di = (v_cmd - r_o * cur - v) / p.l
            dv = (np.sum(cur * active) - i_load) / p.c
            return np.concatenate([[dv], di])

        for k in range(n_steps):
            active = np.ones(p.n)
            if remove_psu and t[k] >= p.remove_at:
                active[0] = 0.0
            k1 = f(s, il[k], active)
            k2 = f(s + 0.5 * p.dt * k1, il[k], active)
            k3 = f(s + 0.5 * p.dt * k2, il[k], active)
            k4 = f(s + p.dt * k3, il[k], active)
            s = s + p.dt / 6 * (k1 + 2 * k2 + 2 * k3 + k4)
            if remove_psu and t[k + 1] >= p.remove_at:
                s[1] = 0.0
            V[k + 1] = s[0]
            I[k + 1] = s[1:]
        V[0] = s[0]
        I[0] = s[1:]
        return t, V, I
    return patched_everywhere("simulate", bad)


def bus_equation_sign_flipped():
    real = model_mod.simulate

    def bad(p, remove_psu=True):
        import numpy as np
        import droop.model as mm
        r_o = p.r_o_arr()
        n_steps = int(round(p.t_end / p.dt))
        t = np.arange(n_steps + 1) * p.dt
        il = mm.load_profile(p, t)
        V = np.zeros(n_steps + 1)
        I = np.zeros((n_steps + 1, p.n))
        s = np.concatenate([[p.v0], np.full(p.n, p.i_load0 / p.n)])

        def f(st, i_load, active):
            v = st[0]
            cur = st[1:]
            v_cmd = p.v0 - p.m * cur
            di = (v_cmd - r_o * cur - v) / p.l
            dv = (i_load - np.sum(cur * active)) / p.c   # sign flipped
            return np.concatenate([[dv], di])

        for k in range(n_steps):
            active = np.ones(p.n)
            if remove_psu and t[k] >= p.remove_at:
                active[0] = 0.0
            k1 = f(s, il[k], active)
            k2 = f(s + 0.5 * p.dt * k1, il[k], active)
            k3 = f(s + 0.5 * p.dt * k2, il[k], active)
            k4 = f(s + p.dt * k3, il[k], active)
            s = s + p.dt / 6 * (k1 + 2 * k2 + 2 * k3 + k4)
            if remove_psu and t[k + 1] >= p.remove_at:
                s[1] = 0.0
            V[k + 1] = s[0]
            I[k + 1] = s[1:]
        V[0] = s[0]
        I[0] = s[1:]
        return t, V, I
    return patched_everywhere("simulate", bad)


MUTANTS = [
    ("M1", "droop sign flipped (positive droop)", droop_sign_flipped),
    ("M2", "zero droop (m = 0)", zero_droop),
    ("M3", "inductor dynamics sign flipped (L < 0)", inductor_sign_flipped),
    ("M4", "bus capacitance 1000x too small", tiny_capacitance),
    ("M5", "load step removed", no_load_step),
    ("M6", "unplug does not disconnect PSU 0", unplug_not_disconnecting),
    ("M7", "droop on neighbor's current", droop_on_neighbor_current),
    ("M8", "bus equation sign flipped", bus_equation_sign_flipped),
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
    print("PSU droop share 65 - negative gate (each mutant breaks one "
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
