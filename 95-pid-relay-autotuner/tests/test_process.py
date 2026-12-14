"""Processes: FOPDT exactness, dead time, analytic ultimate, relay unit."""

import math

import numpy as np
import pytest

from relay_tuner.process import (FOPDTProcess, HysteresisRelay, ProcessConfig,
                                 SOPDTProcess, analytic_ultimate, make_process)

CFG = ProcessConfig()


def test_fopdt_steady_state_gain():
    p = FOPDTProcess(CFG)
    for _ in range(int(12 * CFG.time_constant_s / CFG.dt_s)):
        p.step(4.0)
    assert p.y == pytest.approx(CFG.gain * 4.0, rel=1e-3)


def test_fopdt_time_constant():
    p = FOPDTProcess(CFG)
    for _ in range(int(12 * CFG.time_constant_s / CFG.dt_s)):
        p.step(4.0)
    # one tau PLUS the dead time before the 63.2% comparison
    p2 = FOPDTProcess(CFG)
    for _ in range(int((CFG.time_constant_s + CFG.dead_time_s)
                       / CFG.dt_s)):
        p2.step(4.0)
    span = CFG.gain * 4.0 - CFG.y_init
    assert (p2.y - CFG.y_init) / span == pytest.approx(
        1 - math.exp(-1.0), rel=0.02)


def test_dead_time_holds_output():
    p = FOPDTProcess(CFG)                      # dead_samples = 150
    y0 = p.y
    # step the heater UP (u 10% -> 14%: steady 70 degC, above y0 = 50)
    for _ in range(CFG.dead_samples):
        p.step(14.0)
    assert p.y == y0                           # nothing arrives before theta
    for _ in range(10):
        p.step(14.0)
    assert p.y > y0 + 1e-6


def test_sopdt_smaller_initial_slope():
    s = ProcessConfig(second_pole_s=30.0)
    f = make_process(ProcessConfig())
    s2 = make_process(s)
    for _ in range(int(25.0 / CFG.dt_s)):      # past the 15 s dead time
        f.step(6.0)
        s2.step(6.0)
    # S-shaped start: the SOPDT moves less in magnitude (u is a
    # DOWNWARD step here, so compare absolute deviations)
    assert abs(s2.y - CFG.y_init) < abs(f.y - CFG.y_init)


def test_analytic_ultimate_satisfies_phase_condition():
    for theta in (5.0, 15.0, 30.0):
        ku, pu = analytic_ultimate(5.0, 120.0, theta)
        w = 2 * math.pi / pu
        assert math.atan(w * 120.0) + w * theta == pytest.approx(
            math.pi, abs=1e-6)
        assert ku == pytest.approx(math.sqrt(1 + (w * 120.0) ** 2) / 5.0,
                                   rel=1e-9)


def test_analytic_ultimate_hysteresis_lowers_frequency():
    # the relay's hysteresis adds asin(eps/a) of LOOP phase lag, so the
    # process itself must supply less: the identified point moves to a
    # LOWER frequency (longer Pu) with a SMALLER Ku
    ku0, pu0 = analytic_ultimate(5.0, 120.0, 15.0, 0.0)
    ku1, pu1 = analytic_ultimate(5.0, 120.0, 15.0, 0.3)
    assert ku1 < ku0 and pu1 > pu0


def test_relay_hysteresis_transitions():
    r = HysteresisRelay(3.0, 0.2, 50.0)
    assert r.update(50.0) == 3.0               # inside band: holds
    assert r.update(50.3) == -3.0              # above upper edge: -h
    assert r.update(49.9) == -3.0              # inside band: holds
    assert r.update(49.7) == 3.0               # below lower edge: +h
    with pytest.raises(ValueError):
        HysteresisRelay(0.0, 0.2, 50.0)


def test_invalid_process_configs_rejected():
    with pytest.raises(ValueError):
        ProcessConfig(gain=0.0)
    with pytest.raises(ValueError):
        ProcessConfig(time_constant_s=-1.0)
    with pytest.raises(ValueError):
        ProcessConfig(dead_time_s=-1.0)
    with pytest.raises(ValueError):
        ProcessConfig(second_pole_s=0.0)
    with pytest.raises(ValueError):
        ProcessConfig(dt_s=0.0)
