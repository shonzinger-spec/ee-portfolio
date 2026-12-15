"""Negative gate: main.py's checks must fail when any one safeguard breaks.

Each mutant patches exactly one safeguard - the L-match load-reactance
absorption sign, the L-match shunt denominator, the Pi u-transform sign,
the Pi load-susceptance term, the T shunt susceptance, the T load
absorption, the VSWR formula, or the physical L/C frequency law - and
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
import matcher.matcher as m_mod  # noqa: E402


@contextlib.contextmanager
def patched(target, name, value):
    original = getattr(target, name)
    setattr(target, name, value)
    try:
        yield original
    finally:
        setattr(target, name, original)


@contextlib.contextmanager
def patched_everywhere(name, value, targets=(m_mod, main)):
    with contextlib.ExitStack() as stack:
        for t in targets:
            if hasattr(t, name):
                stack.enter_context(patched(t, name, value))
        yield


def l_absorption_sign_flipped():
    """L series-first absorbs X_L with the wrong sign: L01 fails."""
    def bad(z_load, z0):
        zl = complex(z_load)
        r, xl = zl.real, zl.imag
        if r <= z0:
            q = math.sqrt(z0 / r - 1.0)
            b = q / z0
            return {"x_series": b * z0 * r + xl, "b_shunt": b,
                    "series_first": True, "q": q}
        return m_mod.solve_l(z_load, z0)
    return patched_everywhere("solve_l", bad)


def l_shunt_wrong_denominator():
    """L shunt B = q/R_L instead of q/Z0: L01/L02 fail."""
    def bad(z_load, z0):
        zl = complex(z_load)
        r, xl = zl.real, zl.imag
        if r <= z0:
            q = math.sqrt(z0 / r - 1.0)
            b = q / r
            return {"x_series": b * z0 * r - xl, "b_shunt": b,
                    "series_first": True, "q": q}
        return m_mod.solve_l(z_load, z0)
    return patched_everywhere("solve_l", bad)


def pi_u_sign_flipped():
    """Pi load-side transform u taken negative: P01 fails."""
    real = m_mod.solve_pi

    def bad(z_load, z0, rv):
        s = real(z_load, z0, rv)
        s["u"] = -s["u"]
        s["x_series"] = s["q2"] * rv + s["u"]
        zl = complex(z_load)
        g = zl.real / abs(zl) ** 2
        bl = -zl.imag / abs(zl) ** 2
        s["b_load"] = -s["u"] * g / rv - bl
        return s
    return patched_everywhere("solve_pi", bad)


def pi_load_susceptance_ignored():
    """Pi drops the -B_L term in the load-side shunt: P01 fails for a
    reactive load."""
    real = m_mod.solve_pi

    def bad(z_load, z0, rv):
        s = real(z_load, z0, rv)
        zl = complex(z_load)
        g = zl.real / abs(zl) ** 2
        s["b_load"] = -s["u"] * g / rv
        return s
    return patched_everywhere("solve_pi", bad)


def t_shunt_missing_q2():
    """T shunt B = q1/R_v (q2 term dropped): T01 fails."""
    def bad(z_load, z0, rv):
        zl = complex(z_load)
        r, xl = zl.real, zl.imag
        q1 = math.sqrt(rv / r - 1.0)
        q2 = math.sqrt(rv / z0 - 1.0)
        return {"x_src": q2 * z0, "b_shunt": q1 / rv,
                "x_load": q1 * r - xl, "rv": rv, "q1": q1, "q2": q2}
    return patched_everywhere("solve_t", bad)


def t_load_reactance_not_absorbed():
    """T load-side series arm ignores X_L: T01/T02 fail."""
    def bad(z_load, z0, rv):
        zl = complex(z_load)
        r = zl.real
        q1 = math.sqrt(rv / r - 1.0)
        q2 = math.sqrt(rv / z0 - 1.0)
        return {"x_src": q2 * z0, "b_shunt": (q1 + q2) / rv,
                "x_load": q1 * r, "rv": rv, "q1": q1, "q2": q2}
    return patched_everywhere("solve_t", bad)


def vswr_inverted():
    """VSWR = (1-|G|)/(1+|G|) instead of (1+|G|)/(1-|G|): V01/V02 fail."""
    def bad(z, z0):
        z = complex(z)
        g = abs((z - z0) / (z + z0))
        if g >= 1.0:
            return 0.0
        return (1 - g) / (1 + g)
    return patched_everywhere("vswr", bad)


def component_law_swapped():
    """series_reactance/shunt_susceptance use the wrong L/C law (X const
    instead of wL, B const instead of wC): design-frequency match of the
    physical networks breaks -> L01..V01 fail via Network.z_in."""
    def bad_series(x0, f, f0):
        return x0 * (f0 / f) if x0 < 0 else x0

    def bad_shunt(b0, f, f0):
        return b0 * (f0 / f) if b0 < 0 else b0
    return patched_everywhere("series_reactance", bad_series), \
        patched_everywhere("shunt_susceptance", bad_shunt)


MUTANTS = [
    ("M1", "L absorbs X_L with wrong sign", l_absorption_sign_flipped),
    ("M2", "L shunt B = q/R_L", l_shunt_wrong_denominator),
    ("M3", "Pi u sign flipped", pi_u_sign_flipped),
    ("M4", "Pi drops load susceptance", pi_load_susceptance_ignored),
    ("M5", "T shunt missing q2 term", t_shunt_missing_q2),
    ("M6", "T ignores X_L", t_load_reactance_not_absorbed),
    ("M7", "VSWR formula inverted", vswr_inverted),
    ("M8", "L/C frequency law swapped", component_law_swapped),
]


def run_mutant(make_patch):
    buffer = io.StringIO()
    try:
        patches = make_patch()
        if isinstance(patches, tuple):
            stack = contextlib.ExitStack()
            for p in patches:
                stack.enter_context(p)
            ctx = stack
        else:
            ctx = patches
        with ctx, contextlib.redirect_stdout(buffer):
            results, _metrics, _ok = main.run_checks(make_plots=False)
    except Exception as exc:  # noqa: BLE001 - a crash IS a result here
        return None, f"{type(exc).__name__}: {exc}"
    return [cid for cid, ok in results if not ok], None


def main_gate():
    print("RF LC matcher 81 - negative gate (each mutant breaks one "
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
