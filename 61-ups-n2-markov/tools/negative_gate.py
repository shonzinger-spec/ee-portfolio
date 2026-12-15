"""Negative gate: main.py's checks must fail when any one safeguard breaks.

Each mutant patches exactly one safeguard - failure rate not scaled by
working modules, per-module repair crews, failure threshold off by one,
unnormalized steady state, lambda in per-second units, blackout tail
probability complemented, leaky generator matrix, P_down counting only
the first down state - and re-runs the full check list.  A mutant is
CAUGHT only if at least one check FAILs; a crash is reported separately
and does not count.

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
import upsrel.model as model_mod  # noqa: E402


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


def failure_rate_not_scaled():
    real = model_mod.build_Q

    def bad(p):
        q = real(p)
        for k in range(p.m):
            q[k, k + 1] = p.lam          # forgot (M-k) factor
        for k in range(p.m + 1):
            q[k, k] = -(q[k].sum())
        return q
    return patched_everywhere("build_Q", bad)


def infinite_repair_crews():
    real = model_mod.build_Q

    def bad(p):
        q = real(p)
        for k in range(1, p.m + 1):
            q[k, k - 1] = k * p.mu       # k crews
        for k in range(p.m + 1):
            q[k, k] = -(q[k].sum())
        return q
    return patched_everywhere("build_Q", bad)


def threshold_off_by_one():
    real = model_mod.p_down

    def bad(p):
        q = model_mod.build_Q(p)
        pi = model_mod.steady_state(q)
        return float(pi[p.fail_from + 1:].sum()), pi   # tolerates 3 down
    return patched_everywhere("p_down", bad)


def unnormalized_steady_state():
    def bad(q):
        return np.ones(q.shape[0]) / q.shape[0]
    return patched_everywhere("steady_state", bad)


def lambda_per_second():
    real_params = model_mod.Params

    def factory(**kw):
        kw = dict(kw)
        kw["mtbf_h"] = kw.get("mtbf_h", real_params().mtbf_h) / 3600.0
        return real_params(**kw)
    return patched(main, "Params", factory)


def blackout_prob_complemented():
    real = model_mod.blackout_exceed_prob

    def bad(p):
        return 1.0 - real(p)
    return patched_everywhere("blackout_exceed_prob", bad)


def leaky_generator():
    real = model_mod.build_Q

    def bad(p):
        q = real(p)
        q[np.diag_indices_from(q)] += 1e-9   # rows no longer sum to 0
        return q
    return patched_everywhere("build_Q", bad)


def p_down_single_state_only():
    real = model_mod.p_down

    def bad(p):
        q = model_mod.build_Q(p)
        pi = model_mod.steady_state(q)
        return float(pi[p.fail_from]), pi
    return patched_everywhere("p_down", bad)


MUTANTS = [
    ("M1", "failure rate not scaled by working count", failure_rate_not_scaled),
    ("M2", "infinite repair crews (k*mu)", infinite_repair_crews),
    ("M3", "failure threshold off by one (k>=4)", threshold_off_by_one),
    ("M4", "steady state not normalized/solved", unnormalized_steady_state),
    ("M5", "lambda in per-second units", lambda_per_second),
    ("M6", "blackout tail prob complemented", blackout_prob_complemented),
    ("M7", "leaky generator (rows != 0)", leaky_generator),
    ("M8", "P_down counts only first down state", p_down_single_state_only),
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
    print("UPS N+2 Markov 61 - negative gate (each mutant breaks one "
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
