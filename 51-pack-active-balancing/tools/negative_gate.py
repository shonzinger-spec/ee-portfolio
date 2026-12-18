"""Negative gate: main.py's checks must fail when any one safeguard breaks.

Each mutant patches exactly one safeguard - donor/receiver swapped, dq
sign flipped, eta > 1 (energy created), alpha = 0 (no transfer), eta
applied to the donor, passive bleed used as active, different seed,
passive also charges the min cell, energy formula missing the square -
and re-runs the full check list.  A mutant is CAUGHT only if at least
one check FAILs; a crash is reported separately and does not count.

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
import bal  # noqa: E402
import bal.model as model_mod  # noqa: E402

PKG = (model_mod, main, bal)


@contextlib.contextmanager
def patched(target, name, value):
    original = getattr(target, name)
    setattr(target, name, value)
    try:
        yield original
    finally:
        setattr(target, name, original)


@contextlib.contextmanager
def patched_everywhere(name, value, targets=PKG):
    with contextlib.ExitStack() as stack:
        for t in targets:
            if hasattr(t, name):
                stack.enter_context(patched(t, name, value))
        yield


def donor_receiver_swapped():
    real = model_mod.step_active

    def bad(v, p):
        v = v.copy()
        i = int(np.argmin(v))          # wrong donor
        j = int(np.argmax(v))          # wrong receiver
        dq = p.alpha * p.c_cell * (v[j] - v[i])
        v[i] -= dq / p.c_cell
        v[j] += p.eta * dq / p.c_cell
        return v, i, j, dq
    return patched_everywhere("step_active", bad)


def dq_sign_flipped():
    real = model_mod.step_active

    def bad(v, p):
        v, i, j, dq = real(v, p)
        v = v.copy()
        v[i] += dq / p.c_cell          # energy moved the wrong way
        v[j] -= p.eta * dq / p.c_cell
        return v, i, j, -dq
    return patched_everywhere("step_active", bad)


def eta_over_one():
    real = model_mod.Params

    def factory(**kw):
        kw = dict(kw)
        kw["eta"] = 1.5
        return real(**kw)
    return patched(main, "Params", factory)


def alpha_zero():
    real = model_mod.Params

    def factory(**kw):
        kw = dict(kw)
        kw["alpha"] = 0.0
        return real(**kw)
    return patched(main, "Params", factory)


def eta_on_donor():
    real = model_mod.step_active

    def bad(v, p):
        v = v.copy()
        i = int(np.argmax(v))
        j = int(np.argmin(v))
        dq = p.alpha * p.c_cell * (v[i] - v[j])
        v[i] -= p.eta * dq / p.c_cell
        v[j] += dq / p.c_cell
        return v, i, j, dq
    return patched_everywhere("step_active", bad)


def passive_used_as_active():
    real = model_mod.step_active
    pas = model_mod.step_passive

    def bad(v, p):
        v2, i, dq = pas(v, p)
        return v2, i, -1, dq
    return patched_everywhere("step_active", bad)


def different_seed():
    real = model_mod.Params

    def factory(**kw):
        kw = dict(kw)
        kw["seed"] = 7
        return real(**kw)
    return patched(main, "Params", factory)


def passive_also_charges_min():
    real = model_mod.step_passive

    def bad(v, p):
        v = v.copy()
        i = int(np.argmax(v))
        j = int(np.argmin(v))
        dq = p.beta * p.c_cell * max(v[i] - p.v0, 0.0)
        v[i] -= dq / p.c_cell
        v[j] += dq / p.c_cell          # passive magically gains charge
        return v, i, dq
    return patched_everywhere("step_passive", bad)


def energy_missing_square():
    def bad(v, p):
        return 0.5 * p.c_cell * float(np.sum(v))
    return patched_everywhere("pack_energy", bad)


MUTANTS = [
    ("M1", "donor/receiver swapped", donor_receiver_swapped),
    ("M2", "dq sign flipped (lo -> hi)", dq_sign_flipped),
    ("M3", "eta = 1.5 (energy created)", eta_over_one),
    ("M4", "alpha = 0 (no transfer)", alpha_zero),
    ("M5", "eta applied to donor not receiver", eta_on_donor),
    ("M6", "passive bleed used as active", passive_used_as_active),
    ("M7", "different seed", different_seed),
    ("M8", "passive also charges min cell", passive_also_charges_min),
    ("M9", "energy formula missing V^2", energy_missing_square),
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
    print("Pack active balancing 51 - negative gate (each mutant breaks "
          "one safeguard)")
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
