"""Negative gate: main.py's checks must fail when any one safeguard breaks.

Each mutant patches exactly one safeguard - Arrhenius sign, Celsius vs
Kelvin, missing DoD exponent, fade not accumulated, SoH taken from R,
EOL threshold moved, C-rate exponent sign, voltage exponent dropped -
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
import soh.model as model_mod  # noqa: E402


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


def arrhenius_sign_flipped():
    return patched(model_mod, "EA_CAL", -model_mod.EA_CAL)


def celsius_not_kelvin():
    real = model_mod.Params

    class Bad(real):
        @property
        def t_k(self):
            return self.t_c          # forgot +273.15
    return patched_everywhere("Params", Bad)


def dod_exponent_dropped():
    return patched(model_mod, "BETA", 0.0)


def fade_not_accumulated():
    real = model_mod.simulate

    def bad(p):
        s = real(p)
        n = len(s["soh"])
        per_day = s["f_cal"] + s["f_cyc_ah"] * s["ah_day"] / p.q0_ah
        s = dict(s)
        s["soh"] = 1.0 - np.full(n, per_day)     # no cumsum
        s["r_rel"] = 1.0 + model_mod.K_R * np.full(n, per_day)
        return s
    return patched_everywhere("simulate", bad)


def soh_from_resistance():
    real = model_mod.simulate

    def bad(p):
        s = dict(real(p))
        s["soh"] = 2.0 - s["r_rel"]               # SoH from R instead of Q
        return s
    return patched_everywhere("simulate", bad)


def eol_threshold_moved():
    real = model_mod.Params

    def factory(**kw):
        kw = dict(kw)
        kw["eol_soh"] = 0.70
        return real(**kw)
    return patched(main, "Params", factory)


def crate_exponent_sign_flipped():
    return patched(model_mod, "ALPHA", -model_mod.ALPHA)


def voltage_exponent_dropped():
    return patched(model_mod, "GAMMA", 1.0)


MUTANTS = [
    ("M1", "Arrhenius sign flipped", arrhenius_sign_flipped),
    ("M2", "Celsius used instead of Kelvin", celsius_not_kelvin),
    ("M3", "DoD exponent dropped", dod_exponent_dropped),
    ("M4", "fade not accumulated (no cumsum)", fade_not_accumulated),
    ("M5", "SoH taken from R growth", soh_from_resistance),
    ("M6", "EOL threshold moved to 70%", eol_threshold_moved),
    ("M7", "C-rate exponent sign flipped", crate_exponent_sign_flipped),
    ("M8", "voltage exponent dropped to 1", voltage_exponent_dropped),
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
    print("Battery SoH 59 - negative gate (each mutant breaks one "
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
