"""Negative gate: main.py's checks must fail when any one safeguard breaks.

Each mutant patches exactly one safeguard - wrong mutual formula, cap
formula missing w^2, load dropped from the secondary, input power from
the wrong current, misalignment sweep frozen at one k, LCC shunt-cap
formula wrong, 85 Hz instead of 85 kHz, secondary cap on the wrong
inductor - and re-runs the full check list.  A mutant is CAUGHT only if
at least one check FAILs; a crash is reported separately and does not
count.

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
import wpt.model as model_mod  # noqa: E402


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


def wrong_mutual():
    def bad(k, l1=model_mod.L1, l2=model_mod.L2):
        return k * l1 * l2               # wrong formula (units off)
    return patched_everywhere("mutual", bad)


def cap_missing_w2():
    def bad(w=model_mod.W0, l1=model_mod.L1):
        return 1.0 / l1                  # forgot w^2
    return patched_everywhere("c_ss1", bad)


def load_dropped():
    real = model_mod.solve_ss

    def bad(k, c1, c2, rl, w=model_mod.W0, vs=model_mod.VS1):
        return real(k, c1, c2, 0.0, w=w, vs=vs)   # RL shorted out
    return patched_everywhere("solve_ss", bad)


def input_power_wrong_current():
    real = model_mod.solve_ss

    def bad(k, c1, c2, rl, w=model_mod.W0, vs=model_mod.VS1):
        r = real(k, c1, c2, rl, w=w, vs=vs)
        r = dict(r)
        r["p_in"] = float(np.real(vs * np.conj(r["i2"])))  # wrong current
        r["eff"] = r["p_out"] / r["p_in"] if r["p_in"] != 0 else 1e9
        return r
    return patched_everywhere("solve_ss", bad)


def sweep_frozen():
    real = model_mod.sweep_k

    def bad(topology, rl, ks=(0.1, 0.2, 0.3, 0.4, 0.5)):
        return real(topology, rl, (0.3,) * len(ks))   # k ignored
    return patched_everywhere("sweep_k", bad)


def lcc_shunt_cap_wrong():
    def bad(w=model_mod.W0, lf=model_mod.LF, l1=model_mod.L1):
        return 1.0 / (w ** 2 * l1)        # forgot +lf
    return patched_everywhere("c_lcc_p", bad)


def hz_not_khz():
    real_ss = model_mod.solve_ss
    real_lcc = model_mod.solve_lcc

    def bad_ss(k, c1, c2, rl, w=model_mod.W0, vs=model_mod.VS1):
        return real_ss(k, c1, c2, rl, w=2 * np.pi * 85.0, vs=vs)

    def bad_lcc(k, cf, cp, c2, rl, w=model_mod.W0, vs=model_mod.VS1):
        return real_lcc(k, cf, cp, c2, rl, w=2 * np.pi * 85.0, vs=vs)

    @contextlib.contextmanager
    def both():
        with patched_everywhere("solve_ss", bad_ss), \
                patched_everywhere("solve_lcc", bad_lcc):
            yield
    return both()


def secondary_cap_wrong_inductor():
    def bad(w=model_mod.W0, l2=model_mod.L2):
        return 2.0 / (w ** 2 * l2)       # 2x off nominal
    return patched_everywhere("c_ss2", bad)


MUTANTS = [
    ("M1", "mutual = k*L1 (wrong formula)", wrong_mutual),
    ("M2", "C1 formula missing w^2", cap_missing_w2),
    ("M3", "load dropped from secondary", load_dropped),
    ("M4", "input power from wrong current", input_power_wrong_current),
    ("M5", "misalignment sweep frozen at k=0.3", sweep_frozen),
    ("M6", "LCC shunt cap missing +Lf", lcc_shunt_cap_wrong),
    ("M7", "85 Hz instead of 85 kHz", hz_not_khz),
    ("M8", "secondary cap on L1 not L2", secondary_cap_wrong_inductor),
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
    print("WPT resonant charger 57 - negative gate (each mutant breaks "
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
