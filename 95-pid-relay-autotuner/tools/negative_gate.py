"""Negative gate: main.py's checks must fail when any one safeguard breaks.

Each mutant patches exactly one safeguard - the ultimate-gain formula, the
period extraction, the relay bias level, the hysteresis chattering guard,
the Ziegler-Nichols constants, the Tyreus-Luyben constants, the derivative
term wiring, or the relay's oscillation itself - and re-runs the full
check list.  A mutant is CAUGHT only if at least one check FAILs; a crash
is reported separately and does not count.

Boundary reasoning the mutants deliberately respect:

- M1 halves the describing-function gain (2h instead of 4h over pi*a):
  M02 compares Ku against the analytic point and fails outright, and the
  detuned loops inherit the error.
- M2 reports the HALF period (mean of adjacent crossings of alternating
  direction instead of same-direction): Pu halves, M03 fails, and the
  Ti/Td terms inherit the error.
- M3 sets the heater bias to half the level that holds y_sp: the limit
  cycle then centres BELOW the bias band, the peak/valley amplitudes go
  asymmetric and the extracted Ku reads high - M02's analytic comparison
  catches the bias.  The relay still oscillates, so nothing crashes.
- M4 removes the hysteresis (eps = 0) for the whole run: the noise
  scenario of E01 then chatters - dozens of extra relay switches per
  cycle - and E01's switch-count bound fails.
- M5/M6 scramble one rule's constants (0.6->0.4 / 0.5->0.7 / 0.125->0.2
  and Ku/3 / 3Pu / Pu/4): M04/M05 pin the formulas exactly, so the
  catch is immediate and total.
- M7 wires the identified derivative to zero in the APPLIED PID (a
  commissioning wiring fault): the rule checks M04/M05 stay green (the
  output was correct - it was never applied) while R01's overshoot
  window fails (40% -> 77% on the ZN loop).
- M8 omits the heater bias from the relay: a symmetric +/-3% output
  around zero settles the process at K*(+/-3%) = +/-15 degC, the band at
  50 degC is never reached, no limit cycle forms and M01 fails with the
  honest unconverged flag.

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
import relay_tuner.pid as pid_mod  # noqa: E402
import relay_tuner.relay as relay_mod  # noqa: E402
from relay_tuner import RelayTestConfig, tuning_rules  # noqa: E402
from relay_tuner.tuner import TuningResult  # noqa: E402


@contextlib.contextmanager
def patched(target, name, value):
    original = getattr(target, name)
    setattr(target, name, value)
    try:
        yield original
    finally:
        setattr(target, name, original)


def ku_formula_halved():
    """2h/(pi*a) instead of 4h/(pi*a): the describing-function magnitude
    is halved and every tuned term inherits the error."""
    real = main.run_relay_test

    def halved(*args, **kwargs):
        res = real(*args, **kwargs)
        res.ku = res.ku / 2.0
        return res

    return patched(main, "run_relay_test", halved)


def period_reported_as_half():
    """Adjacent (alternating-direction) crossing intervals averaged:
    that is the HALF period - Pu halves and M03 fails."""
    real = main.run_relay_test

    def half_period(*args, **kwargs):
        res = real(*args, **kwargs)
        res.pu_s = res.pu_s / 2.0
        return res

    return patched(main, "run_relay_test", half_period)


def heater_bias_wrong():
    """The relay bias set to half the level that holds y_sp: the limit
    cycle drifts below the band, the peak/valley extraction sees an
    asymmetric wave and Ku reads high - M02's analytic comparison fails
    while the relay still cycles (no crash)."""
    real = main.run_relay_test

    def wrong_bias(*args, **kwargs):
        cfg = args[1] if len(args) > 1 else kwargs["test_cfg"]
        cfg = dataclasses_replace(cfg, u_bias_percent=0.5 * cfg.y_sp_deg_c
                                  / args[0].gain)
        return real(args[0], cfg, *args[2:], **kwargs)

    return patched(main, "run_relay_test", wrong_bias)


def hysteresis_removed():
    """eps = 0 for every relay: with transmitter noise the relay flips on
    every noise excursion - E01's switch-count bound fails."""
    real_cfg = main.RelayTestConfig

    def no_eps(**kwargs):
        return real_cfg(**{**kwargs, "hysteresis_deg_c": 0.0})

    return patched(main, "RelayTestConfig", no_eps)


def zn_constants_scrambled():
    """0.4*Ku / 0.7*Pu / 0.2*Pu instead of 0.6 / 0.5 / 0.125 - M04 pins
    the rule exactly."""
    real = main.tuning_rules

    def scrambled(ku, pu):
        zn, tl = real(ku, pu)
        return (TuningResult("ziegler-nichols", 0.4 * ku, 0.7 * pu,
                             0.2 * pu), tl)

    return patched(main, "tuning_rules", scrambled)


def tl_constants_scrambled():
    """Ku/3 / 3Pu / Pu/4 instead of Ku/2.2 / 2.2Pu / Pu/6.3 - M05 pins
    the rule exactly."""
    real = main.tuning_rules

    def scrambled(ku, pu):
        zn, tl = real(ku, pu)
        return (zn, TuningResult("tyreus-luyben", ku / 3.0, 3.0 * pu,
                                 pu / 4.0))

    return patched(main, "tuning_rules", scrambled)


def derivative_term_unwired():
    """The identified Td never reaches the applied PID (td = 0 in the
    loop while the tuner output still reports it): the ZN loop's damping
    collapses and R01's overshoot window fails."""
    real = main.PIDConfig

    def no_d(**kwargs):
        return real(**{**kwargs, "td_s": 0.0})

    return patched(main, "PIDConfig", no_d)


def relay_bias_omitted():
    """The relay outputs +/-h around ZERO instead of around the operating
    point: the process settles at K*(+/-h) = +/-15 degC, the 50 degC band
    is never entered, no limit cycle forms - M01 fails on the honest
    unconverged flag."""
    real = main.run_relay_test

    def no_bias(*args, **kwargs):
        cfg = args[1] if len(args) > 1 else kwargs["test_cfg"]
        cfg = dataclasses_replace(cfg, u_bias_percent=0.0)
        return real(args[0], cfg, *args[2:], **kwargs)

    return patched(main, "run_relay_test", no_bias)


import dataclasses  # noqa: E402  (used by the wrappers above)


def dataclasses_replace(obj, **kw):
    return dataclasses.replace(obj, **kw)


MUTANTS = [
    ("M1", "Ku formula halved (2h/(pi*a))",
     ku_formula_halved),
    ("M2", "period reported as half period",
     period_reported_as_half),
    ("M3", "heater bias at half the holding level",
     heater_bias_wrong),
    ("M4", "relay hysteresis removed (eps = 0)",
     hysteresis_removed),
    ("M5", "Ziegler-Nichols constants scrambled",
     zn_constants_scrambled),
    ("M6", "Tyreus-Luyben constants scrambled",
     tl_constants_scrambled),
    ("M7", "derivative term unwired in the applied PID",
     derivative_term_unwired),
    ("M8", "relay bias omitted (process never reaches band)",
     relay_bias_omitted),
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
    print("Relay-feedback PID autotuner 95 - negative gate (each mutant "
          "breaks one safeguard)")
    baseline, crash = run_mutant(contextlib.nullcontext)
    if crash or baseline:
        print(f"baseline: {'crashed: ' + crash if crash else 'FAILING ' + ', '.join(baseline)}")
        return 1
    print("baseline: all checks pass")
    caught = 0
    for mutant_id, description, make_patch in MUTANTS:
        failed, crash = run_mutant(make_patch)
        if crash:
            print(f"  {mutant_id:<4s} {description:<52s} {'CRASHED':<11s} {crash}")
            continue
        verdict = "caught" if failed else "NOT CAUGHT"
        caught += bool(failed)
        print(f"  {mutant_id:<4s} {description:<52s} {verdict:<11s} "
              f"failing: {', '.join(failed) if failed else '-'}")
    print(f"\n{caught}/{len(MUTANTS)} mutants caught")
    return 0 if caught == len(MUTANTS) else 1


if __name__ == "__main__":
    sys.exit(main_gate())
