from dataclasses import replace
import csv
import json
import math
import subprocess
import sys

import numpy as np
import pytest

from motornvh.model import (ControllerError, MotorConfig, cancelling_current, compare, current_path_response,
                            injection_command, mount_acceleration, ripple_torque, sensitivity, simulate,
                            spectrum_amplitude, torque_from_current)

C = MotorConfig()
STEADY = replace(C, q_current_ripple_a=0.0)


@pytest.fixture(scope="module")
def result():
    return compare(C)


def mount_gain(f, c=C):
    s, wn = 2j * np.pi * f, 2 * np.pi * c.mount_natural_hz
    return s * s / (s * s + 2 * c.mount_damping_ratio * wn * s + wn**2) / c.torsional_inertia_kg_m2 * c.mount_radius_m


def test_ripple_torque_by_hand():
    # 45 A: 45^2 / (1 + 0.25) = 1620 A^2, at 0.08 m.
    theta = math.radians(10)
    expected = .08 * 1620 * (.004 * math.sin(math.radians(60) + .35) + .0018 * math.sin(math.radians(120) - .7))
    assert ripple_torque(45.0, theta, C) == pytest.approx(expected)
    assert ripple_torque(-45.0, theta, C) == pytest.approx(expected)


def test_torque_levels_off_with_current():
    assert torque_from_current(45.0, C) == pytest.approx(.08 * 45 - 2e-6 * 45**3)
    slopes = np.diff(torque_from_current(np.linspace(0, 65, 50), C))
    assert np.all(slopes > 0) and np.all(np.diff(slopes) < 0)


@pytest.mark.parametrize("f", [90.0, 180.0, 275.0, 540.0])
def test_mount_matches_its_exact_response(f):
    dt = 1 / 60_000
    t = np.arange(30_000) * dt
    a = mount_acceleration(.5 * np.sin(2 * np.pi * f * t), dt, C)[-20_000:]
    assert spectrum_amplitude(a, 60_000, f) == pytest.approx(.5 * abs(mount_gain(f)), rel=2e-3)


def test_current_path_matches_a_simulated_command():
    f, period, sub = 360.0, 1 / C.control_rate_hz, 200
    updates = 1500
    command = np.cos(2 * np.pi * f * np.arange(updates) * period)
    held = np.repeat(np.r_[0, command[:-1]], sub)
    dt, i, out = period / sub, 0.0, np.empty(len(held))
    for k, value in enumerate(held):
        out[k] = i
        i += (1 - math.exp(-dt / C.current_loop_tau_s)) * (value - i)
    tail = 1000 * sub
    t = np.arange(len(held))[-tail:] * dt
    measured = 2 * np.mean(out[-tail:] * np.exp(-2j * np.pi * f * t))
    assert abs(measured - current_path_response(f, C)) < 5e-3


@pytest.mark.parametrize("iq", [20.0, 45.0, -45.0])
def test_cancelling_current_leaves_neither_order(iq):
    theta = np.arange(720) * 2 * np.pi / 720
    a, b = cancelling_current(iq, C)[0]
    total = iq + (a * np.exp(6j * theta) + b * np.exp(12j * theta)).real
    left = ripple_torque(total, theta, C) + torque_from_current(total, C) - torque_from_current(iq, C)
    before = ripple_torque(iq, theta, C)
    for order in (6, 12):
        amplitude = lambda x: 2 * abs(np.mean(x * np.exp(-1j * order * theta)))
        assert amplitude(left) < 1e-9 < .05 * amplitude(before)


def test_injection_removes_both_orders_and_leaves_what_it_creates(result):
    base, comp = result["baseline"]["metrics"], result["compensated"]["metrics"]
    for name in ("torque_harmonic_6_nm", "torque_harmonic_12_nm"):
        assert comp[name] < .005 * base[name]
    # The injection makes weaker ripple at orders 18 and 24, so the total falls by 90%, not 100%.
    assert 88 < result["reductions"]["torque_ripple_reduction_pct"] < 92
    assert 86 < result["reductions"]["vibration_proxy_reduction_pct"] < 92
    assert -.1 < comp["average_torque_change_nm"] < -.05


def test_reductions_follow_from_the_traces(result):
    start = len(result["baseline"]["time_s"]) // 5
    rms = lambda run, name: np.std(run[name][start:])
    for name, key in (("torque_ripple_nm", "torque_ripple_reduction_pct"), ("mount_acceleration_m_s2", "vibration_proxy_reduction_pct")):
        expected = 100 * (1 - rms(result["compensated"], name) / rms(result["baseline"], name))
        assert result["reductions"][key] == pytest.approx(expected, abs=.5)


def test_baseline_vibration_matches_the_exact_response():
    m = simulate(STEADY, False)["metrics"]
    exact = math.hypot(m["torque_harmonic_6_nm"] * abs(mount_gain(180)), m["torque_harmonic_12_nm"] * abs(mount_gain(360))) / math.sqrt(2)
    assert m["mount_acceleration_rms_m_s2"] == pytest.approx(exact, rel=5e-3)


def test_result_does_not_depend_on_the_plant_step(result):
    fine = compare(replace(C, plant_steps_per_control=40))
    for key, value in result["reductions"].items():
        assert fine["reductions"][key] == pytest.approx(value, abs=.1)
    assert fine["baseline"]["metrics"]["mount_acceleration_rms_m_s2"] == pytest.approx(
        result["baseline"]["metrics"]["mount_acceleration_rms_m_s2"], rel=1e-3)


def test_wrong_knowledge_costs_performance():
    r = {row["case"]: row["torque_ripple_reduction_pct"] for row in sensitivity(C)}
    angles = [r["perfect knowledge"]] + [r[f"rotor angle off by {n}"] for n in ("1 degree", "2 degrees", "5 degrees", "10 degrees")]
    assert np.all(np.diff(angles) < -3)
    assert angles[3] < 50 and angles[4] < 0
    for name in ("force believed 20% too large", "force believed 20% too small", "current loop believed 30% too slow"):
        assert 70 < r[name] < r["perfect knowledge"] - 3


def test_angle_error_turns_the_injection():
    # At order 6, an electrical angle error e leaves about |1 - exp(6je)| of the ripple.
    only6 = replace(STEADY, force_harmonic_12_n_per_a2=0.0)
    base, off = simulate(only6, False), simulate(only6, True, ControllerError(angle_deg=5))
    left = off["metrics"]["torque_harmonic_6_nm"] / base["metrics"]["torque_harmonic_6_nm"]
    assert left == pytest.approx(2 * math.sin(math.radians(15)), rel=.15)


@pytest.mark.parametrize("mean", [55.0, -55.0])
def test_current_limit_holds_in_both_directions(mean):
    free = simulate(replace(STEADY, q_current_mean_a=mean))["metrics"]
    assert free["peak_total_q_current_a"] > 62
    tight = simulate(replace(STEADY, q_current_mean_a=mean, q_current_limit_a=60.0))["metrics"]
    assert 59 < tight["peak_total_q_current_a"] <= 60 + 1e-9


def test_command_leads_the_current_it_should_produce():
    theta = 2 * np.pi * 30 * np.arange(0, .1, 1 / 6000)
    command = injection_command(np.full(len(theta), 45.0), theta, C)
    wanted = cancelling_current(45.0, C)[0]
    for k, order in enumerate((6, 12)):
        size = 2 * np.mean(command[k] * np.exp(-1j * order * theta))
        assert size * current_path_response(30 * order, C) == pytest.approx(wanted[k], rel=1e-6)


def test_no_injection_when_off():
    run = simulate(C, feedforward=False)
    assert np.all(run["injection_6_a"] == 0) and np.all(run["injection_12_a"] == 0)


@pytest.mark.parametrize("name", list(vars(C)))
def test_every_setting_refuses_a_missing_value(name):
    with pytest.raises(ValueError, match="finite"):
        simulate(replace(C, **{name: math.nan}))


@pytest.mark.parametrize("changes, message", [
    (dict(control_rate_hz=3000.0), "control rate"), (dict(mount_damping_ratio=1.0), "damping"), (dict(q_current_limit_a=48.0), "current limit"),
    (dict(q_current_mean_a=-62.0), "current limit"), (dict(torque_saturation_nm_per_a3=1e-5), "keep rising"),
    (dict(torque_saturation_nm_per_a3=-1e-6), "negative"), (dict(plant_steps_per_control=0), "whole number"), (dict(current_loop_tau_s=0.0), "positive"),
    (dict(duration_s=.001), "too short")])
def test_bad_settings_are_refused(changes, message):
    with pytest.raises(ValueError, match=message):
        simulate(replace(C, **changes))


@pytest.mark.parametrize("error", [ControllerError(angle_deg=math.nan), ControllerError(amplitude=-1.0)])
def test_bad_controller_errors_are_refused(error):
    with pytest.raises(ValueError, match="controller errors"):
        simulate(C, True, error)


def test_command_line(tmp_path):
    subprocess.run([sys.executable, "-m", "motornvh", "--out", str(tmp_path)], check=True, capture_output=True)
    summary = json.loads((tmp_path / "summary.json").read_text())
    assert summary["reductions_with_errors"][0]["torque_ripple_reduction_pct"] == summary["reductions_with_perfect_knowledge"]["torque_ripple_reduction_pct"]
    assert len(list(csv.reader((tmp_path / "trace.csv").open()))) == 3001
    assert (tmp_path / "harmonic_cancellation.png").exists()
