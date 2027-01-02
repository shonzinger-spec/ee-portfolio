import csv
import json
import math
import subprocess
import sys
from dataclasses import fields, replace
from pathlib import Path

import numpy as np
import pytest

from gainpid.model import (PID, TRACE, Config, actuator_time_constant, build_schedule, command_jitter, flow_time_constant,
                           interpolate_schedule, inverse_steady_flow, load_scenario, simulate, steady_flow, step_metrics, tracking_metrics, tune, zero_time_constant)

ROOT = Path(__file__).resolve().parents[1]
NAME, CFG, SEGMENTS, DISTURBANCES = load_scenario(ROOT / "examples/pump.json")


@pytest.fixture(scope="module")
def runs():
    return {name: simulate(CFG, SEGMENTS, DISTURBANCES, gains) for name, gains in
            (("scheduled", None), ("mid", tune(.625, CFG)), ("low", tune(.1, CFG)), ("high", tune(1.15, CFG)))}


def test_pump_curves():
    for u in np.linspace(0, 1, 11):
        assert steady_flow(u) == pytest.approx(1.9 * u - .5 * u * u) and inverse_steady_flow(steady_flow(u)) == pytest.approx(u, abs=1e-12)
    assert (actuator_time_constant(.4), flow_time_constant(.4), zero_time_constant(.4)) == pytest.approx((.18, .66, .102))
    for bad in (-.1, 1.5, math.nan):
        with pytest.raises(ValueError):
            inverse_steady_flow(bad)


def test_gains_cancel_the_two_lags():
    for reference in (.1, .6, 1.15):
        u = inverse_steady_flow(reference)
        kp, ki, kd = tune(reference, CFG)
        fast, slow = .08 + .25 * u, .18 + 1.2 * u
        # Zeros of kd s^2 + kp s + ki must be the poles of the pump, and gain times slope / s must be 1 / (0.2 s).
        assert sorted(np.roots([kd, kp, ki]).real) == pytest.approx(sorted([-1 / fast, -1 / slow]))
        assert ki * (1.9 - u) == pytest.approx(1 / .2)


def test_schedule():
    s = build_schedule(CFG)
    assert len(s.reference) == 9 and interpolate_schedule(s, .1) == pytest.approx(tune(.1, CFG)) and interpolate_schedule(s, 1.15) == pytest.approx(tune(1.15, CFG))
    a, b = s.reference[3], s.reference[4]
    assert interpolate_schedule(s, .25 * a + .75 * b) == pytest.approx(tuple(.25 * np.array(tune(a, CFG)) + .75 * np.array(tune(b, CFG))))
    for bad in (.05, 1.2, math.nan):
        with pytest.raises(ValueError):
            interpolate_schedule(s, bad)


def test_trace_follows_the_pump_equations(runs):
    t = {name: runs["scheduled"]["trace"][:, i] for i, name in enumerate(TRACE)}
    h = CFG.dt_s
    a, y = t["actuator"], t["flow"]
    rate = (t["command"] - a) / (.08 + .25 * a)
    assert np.diff(a) / h == pytest.approx(rate[:-1], abs=1e-9)
    flow_rate = ((1.9 - .5 * a) * a + (.03 + .18 * a) * rate + t["disturbance"] - y) / (.18 + 1.2 * a)
    assert np.diff(y) / h == pytest.approx(flow_rate[:-1], abs=1e-9)
    old, rate = t["target"][:-1], np.diff(t["target"]) / h
    hold = 1.9 - np.sqrt(1.9**2 - 2 * old)
    reach = (1.9 - hold) / (.26 + 1.45 * hold - .03 - .18 * hold)
    assert rate == pytest.approx(np.clip((t["reference"][1:] - old) / .2, -hold * reach, (1 - hold) * reach), abs=1e-9)
    assert t["time_s"][4100] == pytest.approx(8.2) and t["disturbance"][4099] == 0 and t["disturbance"][4100] == -.08 and t["disturbance"][4350] == 0
    assert t["reference"][1499] == .2 and t["reference"][1500] == .75 and len(y) == 9000


def test_controller_step_by_hand():
    p = PID(CFG, build_schedule(CFG), (2.0, 3.0, .5))
    p.target, p.integral, p.last_error = .5, .01, .02
    r = p.step(.6, .47, .002)
    target = .5 + .002 * .5
    u = inverse_steady_flow(.5)
    forward = u + (.26 + 1.45 * u - .03 - .18 * u) * .5 / (1.9 - u)
    error = target - .47
    derivative = .002 / (.1 * .5 / 2 + .002) * (error - .02) / .002
    wanted = forward + 2 * error + .01 + .5 * derivative
    assert r["feedforward"] == pytest.approx(forward) and r["unsaturated"] == pytest.approx(wanted) and r["command"] == pytest.approx(min(wanted, 1))
    assert wanted < 1 and p.integral == pytest.approx(.01 + .002 * 3 * error)


def test_a_change_of_gains_does_not_cancel_the_reaction():
    """The fault of the first version: after each change of the request the controller did nothing extra."""
    r = simulate(replace(CFG, duration_s=4.0), [{"start_s": 0, "reference": .2}, {"start_s": 3, "reference": .75}])
    command = r["trace"][:, 4]
    assert command[1500] > command[1499] + .5


def test_small_changes_follow_the_intended_curve():
    """Without limits in play the flow follows a first-order curve with the chosen time constant, at low and at high flow."""
    for start, end in ((.3, .33), (1.0, 1.03)):
        r = simulate(replace(CFG, duration_s=12.0), [{"start_s": 0, "reference": start}, {"start_s": 9, "reference": end}])
        t, y = r["trace"][4500:, 0] - 9, r["trace"][4500:, 2]
        expected = start + (end - start) * (1 - np.exp(-t / .2))
        assert y == pytest.approx(expected, abs=.12 * (end - start))


def test_what_scheduling_buys(runs):
    steps = {name: run["steps"] for name, run in runs.items()}
    assert all(s["settling_time_s"] is not None and s["settling_time_s"] < 2 for s in steps["scheduled"] + steps["high"])
    assert any(s["settling_time_s"] is None for s in steps["mid"]) and sum(s["settling_time_s"] is None for s in steps["low"]) == 2
    assert max(s["overshoot"] for s in steps["low"]) > 2.5 * max(s["overshoot"] for s in steps["scheduled"])
    shaking = [command_jitter(CFG, SEGMENTS, g) for g in (tune(.1, CFG), None, tune(1.15, CFG))]
    assert shaking[0] < shaking[1] < .5 * shaking[2]  # the price of high gains at low flow


def test_noise_reaches_only_the_controller():
    one = [{"start_s": 0, "reference": .3}]
    cfg = replace(CFG, duration_s=8.0)
    gains = (1.0, 0.0, 0.0)  # proportional only: the command shakes exactly as much as the sensor
    assert command_jitter(cfg, one, gains) == pytest.approx(1, abs=.05)
    a, b = simulate(cfg, one, sensor_noise=.01, seed=1)["trace"], simulate(cfg, one, sensor_noise=.01, seed=1)["trace"]
    assert np.array_equal(a, b) and np.std(a[2000:, 2]) < .005


def test_target_waits_for_the_pump(runs):
    trace = runs["scheduled"]["trace"]
    target, flow = trace[:, 10], trace[:, 2]
    assert np.max(np.abs(target - flow)) < .2  # without the limit it runs ahead by several times this


def test_integral_stops_at_a_limit():
    p = PID(CFG, build_schedule(CFG))
    for _ in range(5000):
        r = p.step(1.15, -3, .002)
    assert r["command"] == 1 and p.integral == 0
    p.integral, p.last_error, p.derivative = 5.0, -.15, 0.0
    p.step(1.15, 1.3, .002)
    assert p.integral < 5  # still at the limit, but this error leads away from it


def test_metrics():
    t = np.zeros((1000, len(TRACE)))
    t[:, 0] = np.arange(1000) * .002
    t[:, 1], t[:, 2], t[:, 4] = 1.0, .99, .5
    t[:100, 2], t[200:210, 2], t[:50, 4], t[50:60, 4] = .5, 1.05, 1.0, 0.0
    m = tracking_metrics(t, CFG)
    assert m["rmse"] == pytest.approx(math.sqrt((100 * .25 + 10 * .0025 + 890 * .0001) / 1000)) and m["mae"] == pytest.approx((50 + .5 + 8.9) / 1000)
    assert m["peak_abs_error"] == .5 and m["command_saturation_fraction"] == pytest.approx(.06) and m["final_abs_error"] == pytest.approx(.01)
    cfg = replace(CFG, duration_s=2.0)
    step = step_metrics(t, [{"start_s": 0, "reference": 1.0}], [], cfg)[0]
    assert step["overshoot"] == pytest.approx(.05) and step["settling_time_s"] == pytest.approx(.42)
    assert step_metrics(t, [{"start_s": 0, "reference": 1.0}], [{"start_s": .3, "end_s": .4, "amplitude": .1}], cfg)[0]["settling_time_s"] == pytest.approx(.2)
    assert step_metrics(t, [{"start_s": 0, "reference": 1.0}], [{"start_s": .1, "end_s": .4, "amplitude": .1}], cfg)[0]["settling_time_s"] is None


def test_bad_input_is_refused():
    for item in fields(Config):
        with pytest.raises(ValueError, match=item.name):
            replace(CFG, **{item.name: math.nan})
    for change in ({"command_max": 0.0}, {"reference_max": 1.5}, {"dt_s": .05}, {"schedule_points": 2}, {"derivative_filter_fraction": 0.0}):
        with pytest.raises(ValueError):
            replace(CFG, **change)
    one = [{"start_s": 0, "reference": .5}]
    for segments in ([], [{"start_s": 1, "reference": .5}], one + [{"start_s": 9, "reference": .5}, {"start_s": 3, "reference": .5}], one + [{"start_s": 20, "reference": .5}]):
        with pytest.raises(ValueError, match="segments"):
            simulate(CFG, segments)
    for reference in (1.3, math.nan):
        with pytest.raises(ValueError, match="gain schedule"):
            simulate(CFG, [{"start_s": 0, "reference": reference}])
    for start, end, size in ((1, 2, math.nan), (2, 1, .1), (1, 99, .1)):
        with pytest.raises(ValueError, match="disturbance"):
            simulate(CFG, one, [{"start_s": start, "end_s": end, "amplitude": size}])


def test_command_line(tmp_path, runs):
    command = [sys.executable, "-m", "gainpid", "--output", str(tmp_path), "--scenario"]
    subprocess.run([*command, str(ROOT / "examples/pump.json")], check=True, capture_output=True)
    summary = json.loads((tmp_path / "summary.json").read_text())["controllers"]
    assert summary["scheduled"]["changes_settled"] == 6 and summary["fixed_low_flow"]["slowest_settling_time_s"] is None
    assert summary["fixed_high_flow"]["command_noise_per_sensor_noise_at_low_flow"] > 2 * summary["scheduled"]["command_noise_per_sensor_noise_at_low_flow"]
    assert summary["fixed_mid_flow"]["rmse"] == pytest.approx(runs["mid"]["metrics"]["rmse"])
    with (tmp_path / "steps.csv").open() as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 24 and float(rows[1]["to"]) == .75
    assert (tmp_path / "overview.png").read_bytes().startswith(b"\x89PNG")
    bad = tmp_path / "bad.json"
    bad.write_text('{"name": "x", "segments": []}')
    r = subprocess.run([*command, str(bad)], capture_output=True, text=True)
    assert r.returncode == 2 and "Traceback" not in r.stderr
