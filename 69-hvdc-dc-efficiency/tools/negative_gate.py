"""Negative gate: main.py's checks must fail when any one safeguard breaks.

Each mutant patches exactly one safeguard - single conductor instead of
the out+return pair, loss growing with area, 48 V current used for the
380 V bus, equalized conversion efficiencies, wrong annual hours,
aluminum resistivity, negative loss sign, broken conservation - and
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
import hvdc.model as model_mod  # noqa: E402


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


def single_conductor():
    real = model_mod.conductor_resistance

    def bad(length_m, area_mm2):
        return real(length_m, area_mm2) / 2.0     # forgot return path
    return patched_everywhere("conductor_resistance", bad)


def loss_grows_with_area():
    real = model_mod.line_loss

    def bad(p_it, arch, length_m, area_mm2):
        return real(p_it, arch, length_m, area_mm2) * (area_mm2 / 95.0) ** 2
    return patched_everywhere("line_loss", bad)


def wrong_bus_voltage_for_380():
    real = model_mod.bus_current

    def bad(p_it, arch):
        return p_it / 48.0 if arch == "380vdc" else real(p_it, arch)
    return patched_everywhere("bus_current", bad)


def efficiencies_equalized():
    flat = {a: dict(cfg, stages=[(n, 0.90) for n, _e in cfg["stages"]])
            for a, cfg in model_mod.ARCHITECTURES.items()}
    return patched_everywhere("ARCHITECTURES", flat)


def wrong_hours():
    return patched_everywhere("HOURS_YEAR", 1000.0)


def aluminum_rho():
    return patched_everywhere("RHO_CU", 2.82e-8)


def negative_loss():
    real = model_mod.line_loss

    def bad(p_it, arch, length_m, area_mm2):
        return -real(p_it, arch, length_m, area_mm2)
    return patched_everywhere("line_loss", bad)


def conservation_broken():
    real = model_mod.total_annual_waste

    def bad(p_it, arch, length_m, area_mm2):
        w = real(p_it, arch, length_m, area_mm2)
        w["input_w"] = p_it + 2 * w["line_w"] + w["conv_w"]
        return w
    return patched_everywhere("total_annual_waste", bad)


MUTANTS = [
    ("M1", "single conductor (no return path)", single_conductor),
    ("M2", "loss grows with area", loss_grows_with_area),
    ("M3", "48 V current used for 380 V bus", wrong_bus_voltage_for_380),
    ("M4", "conversion efficiencies equalized", efficiencies_equalized),
    ("M5", "wrong annual hours (1000)", wrong_hours),
    ("M6", "aluminum resistivity", aluminum_rho),
    ("M7", "negative line loss", negative_loss),
    ("M8", "conservation broken (2x line)", conservation_broken),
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
    print("48V vs 380V DC distribution 69 - negative gate (each mutant "
          "breaks one safeguard)")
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
