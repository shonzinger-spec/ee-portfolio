"""PID action signs, anti-windup clamps, tuning rules, step metrics."""

import math

import numpy as np
import pytest

from relay_tuner import (PIDConfig, PIDController, ProcessConfig,
                         RelayTestConfig, analytic_ultimate,
                         closed_loop_step_test, run_relay_test, tuning_rules)
from relay_tuner.process import make_process

PROC = ProcessConfig()
TEST = RelayTestConfig()


def test_proportional_action_sign():
    pid = PIDController(PIDConfig(kp=2.0, ti_s=100.0, td_s=0.0), y_sp=50.0,
                        u_bias=10.0)
    u = pid.step(48.0)                          # 2 degC below setpoint
    assert u == pytest.approx(10.0 + 2.0 * 2.0, abs=1e-9)


def test_integral_drives_to_setpoint():
    proc = make_process(PROC)
    proc.y = 50.0
    proc.buf[:] = 10.0
    pid = PIDController(PIDConfig(kp=1.0, ti_s=20.0, td_s=0.0), y_sp=55.0,
                        u_bias=10.0)
    for _ in range(int(1200.0 / PROC.dt_s)):
        u = pid.step(proc.y)
        proc.step(u)
    assert proc.y == pytest.approx(55.0, abs=0.2)


def test_no_derivative_kick_on_setpoint_change():
    pid = PIDController(PIDConfig(kp=2.0, ti_s=100.0, td_s=10.0), y_sp=50.0,
                        u_bias=10.0)
    pid.step(50.0)
    pid.y_sp = 60.0                             # setpoint jumps 10 degC
    u = pid.step(50.0)
    # derivative acts on the MEASUREMENT (unchanged): only P moves
    assert u == pytest.approx(10.0 + 2.0 * 10.0, abs=1e-6)


def test_output_clamped_to_span():
    pid = PIDController(PIDConfig(kp=50.0, ti_s=100.0, td_s=0.0), y_sp=60.0,
                        u_bias=10.0)
    assert pid.step(0.0) == 100.0               # huge error -> upper clamp
    pid2 = PIDController(PIDConfig(kp=50.0, ti_s=100.0, td_s=0.0), y_sp=30.0,
                         u_bias=10.0)
    assert pid2.step(50.0) == 0.0


def test_integral_clamped_within_headroom():
    pid = PIDController(PIDConfig(kp=5.0, ti_s=10.0, td_s=0.0), y_sp=90.0,
                        u_bias=10.0)
    for _ in range(2000):
        pid.step(50.0)                          # permanent large error
    assert abs(pid.integral) <= 90.0 + 1e-6     # u_max - bias headroom


def test_tuning_rules_formulas():
    zn, tl = tuning_rules(4.0, 60.0)
    assert zn.kp == pytest.approx(2.4) and zn.ti_s == pytest.approx(30.0) \
        and zn.td_s == pytest.approx(7.5)
    assert tl.kp == pytest.approx(4.0 / 2.2) \
        and tl.ti_s == pytest.approx(132.0) \
        and tl.td_s == pytest.approx(60.0 / 6.3)


def test_tl_gentler_than_zn():
    res = run_relay_test(PROC, TEST)
    zn, tl = tuning_rules(res.ku, res.pu_s)
    m_zn = closed_loop_step_test(
        PROC, PIDConfig(kp=zn.kp, ti_s=zn.ti_s, td_s=zn.td_s, dt_s=0.1))
    m_tl = closed_loop_step_test(
        PROC, PIDConfig(kp=tl.kp, ti_s=tl.ti_s, td_s=tl.td_s, dt_s=0.1))
    assert m_tl.overshoot_percent < m_zn.overshoot_percent
    assert abs(m_tl.steady_state_err) <= 0.2


def test_step_metrics_shapes():
    m = closed_loop_step_test(
        PROC, PIDConfig(kp=1.0, ti_s=30.0, td_s=7.0, dt_s=0.1))
    assert m.t_s.shape == m.y_deg_c.shape == m.u_percent.shape
    assert m.overshoot_percent >= 0.0


def test_invalid_pid_configs_rejected():
    with pytest.raises(ValueError):
        PIDConfig(kp=0.0, ti_s=10.0, td_s=0.0)
    with pytest.raises(ValueError):
        PIDConfig(kp=1.0, ti_s=0.0, td_s=0.0)
    with pytest.raises(ValueError):
        PIDConfig(kp=1.0, ti_s=10.0, td_s=-1.0)
    with pytest.raises(ValueError):
        PIDConfig(kp=1.0, ti_s=10.0, td_s=0.0, u_min_percent=90.0,
                  u_max_percent=10.0)
