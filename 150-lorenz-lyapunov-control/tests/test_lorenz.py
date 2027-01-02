import csv
import json
import math
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
from scipy.integrate import solve_ivp

from lorenz.model import (Config, Imperfections, analytical_lyapunov_derivative, control_input, controlled_rhs, load_scenario, lyapunov,
                          raw_control_lyapunov_derivative, robustness, simulate, uncontrolled_rhs)

ROOT = Path(__file__).resolve().parents[1]
CFG = load_scenario(ROOT / "examples/lorenz.json")[1]


@pytest.fixture(scope="module")
def ideal():
    return simulate(CFG)


def test_equations_by_hand():
    q = np.array([2.0, -3.0, 4.0])
    assert uncontrolled_rhs(q, CFG) == pytest.approx([-50, 2 * 24 + 3, -6 - 32 / 3])
    assert control_input(q, CFG) == pytest.approx(38 * 3 - 4) and controlled_rhs(q, CFG) == pytest.approx([60, 51, -6 - 32 / 3])
    assert lyapunov(q) == 14.5
    for bad in ([1, 2], [1, math.nan, 2]):
        with pytest.raises(ValueError):
            lyapunov(np.array(bad))


def test_lyapunov_derivative_for_other_parameters_too():
    rng = np.random.default_rng(150)
    for cfg in (CFG, Config(sigma=3, rho=50, beta=1, damping_gain=.5)):
        for q in rng.normal(size=(200, 3)) * 20:
            by_hand = -(cfg.sigma + cfg.damping_gain) * q[0]**2 - q[1]**2 - cfg.beta * q[2]**2
            assert raw_control_lyapunov_derivative(q, cfg) == pytest.approx(by_hand) == analytical_lyapunov_derivative(q, cfg) and by_hand < 0


def test_trajectory_matches_a_separate_solver():
    """Chaos magnifies tiny differences, so the free part is compared for a shorter time."""
    free = simulate(replace(CFG, duration_s=8.0, control_start_s=7.999))["trace"]
    exact = solve_ivp(lambda t, q: [10 * (q[1] - q[0]), q[0] * (28 - q[2]) - q[1], q[0] * q[1] - 8 / 3 * q[2]], (0, 8), [1, 1, 1],
                      t_eval=free[:, 0], rtol=1e-12, atol=1e-12, method="DOP853").y.T
    assert free[:-2, 1:4] == pytest.approx(exact[:-2], abs=1e-5)
    start = replace(CFG, control_start_s=0.0, duration_s=3.0, initial_state=(-8.0, 9.0, 27.0))
    mine = simulate(start)["trace"]
    exact = solve_ivp(lambda t, q: [-12 * q[0] - 28 * q[1], q[0] * (28 - q[2]) - q[1], q[0] * q[1] - 8 / 3 * q[2]], (0, 3), [-8, 9, 27],
                      t_eval=mine[:, 0], rtol=1e-12, atol=1e-12, method="DOP853").y.T
    assert mine[:, 1:4] == pytest.approx(exact, abs=1e-7)


def test_feedback_starts_on_time_and_stops_the_chaos(ideal):
    t = ideal["trace"]
    assert t[9999, 6] == 0 and t[9999, 5] == 0 and t[10000, 6] == 1 and t[10000, 0] == pytest.approx(10)
    assert t[:10000, 1].min() < -10 and t[:10000, 1].max() > 10 and np.ptp(t[9000:10000, 1]) > 5
    assert t[10000, 5] == pytest.approx(-38 * t[10000, 2] - 2 * t[10000, 1])
    assert np.all(np.diff(t[10000:, 4]) <= 1e-12) and np.all(t[10000:, 7] < 0) and np.linalg.norm(t[-1, 1:4]) < 1e-10
    assert t[5000, 7] == pytest.approx(t[5000, 1:4] @ uncontrolled_rhs(t[5000, 1:4], CFG))


def test_summary(ideal):
    on, s = ideal["trace"][10000:], ideal["summary"]
    size = np.linalg.norm(on[:, 1:4], axis=1)
    assert s["lyapunov_at_control_start"] == pytest.approx(size[0]**2 / 2) and s["final_state_norm"] == pytest.approx(size[-1])
    assert s["maximum_abs_control"] == np.abs(on[:, 5]).max() > 150 and s["rising_lyapunov_samples"] == 0 and s["control_samples"] == 14001
    k = round(s["time_to_one_percent_s"] / .001)
    assert size[k] <= .01 * size[0] < size[k - 1] and np.all(size[k:] <= .01 * size[0])


def test_less_than_ideal_conditions():
    rows = {r["case"]: r for r in robustness(CFG)}
    assert len(rows) == 9
    for name in ("ideal", "control limited to 50", "control limited to 10", "rho 20% higher than assumed", "rho twice as high as assumed", "update every 0.02 s"):
        assert rows[name]["time_to_one_percent_s"] is not None and rows[name]["late_state_norm"] < 1e-3
    assert rows["control limited to 10"]["maximum_abs_control"] == 10 and rows["control limited to 50"]["maximum_abs_control"] == 50
    assert rows["control limited to 10"]["rising_lyapunov_samples"] > 0  # the proof no longer holds, although it still settles
    assert rows["control limited to 10"]["time_to_one_percent_s"] > rows["ideal"]["time_to_one_percent_s"]
    assert .01 < rows["sensor noise 0.1"]["late_state_norm"] < .5
    assert rows["update every 0.05 s"]["time_to_one_percent_s"] is None and rows["update every 0.05 s"]["late_state_norm"] > 10


def test_held_control_changes_only_at_its_updates():
    t = simulate(replace(CFG, duration_s=10.5), Imperfections(update_interval_s=.02))["trace"]
    u = t[10000:, 5]
    changes = np.flatnonzero(np.diff(u)) + 1
    assert len(changes) > 20 and np.all(changes % 20 == 0)
    assert u[20] == pytest.approx(-38 * t[10020, 2] - 2 * t[10020, 1])


def test_changed_system_with_an_unchanged_controller():
    cfg = replace(CFG, duration_s=10.5)
    t, plain = simulate(cfg, Imperfections(true_rho=56.0))["trace"], simulate(cfg)["trace"]
    assert np.array_equal(t[:10001, 1:4], plain[:10001, 1:4])  # the change comes with the feedback, so both start alike
    q = t[10200, 1:4]
    assert t[10200, 5] == pytest.approx(-38 * q[1] - 2 * q[0])
    slope = (t[10201, 2] - t[10199, 2]) / .002
    assert slope == pytest.approx(q[0] * (56 - q[2]) - q[1], rel=1e-3)


def test_very_fast_updates_come_close_to_the_ideal(ideal):
    t = simulate(CFG, Imperfections(update_interval_s=.001))["trace"]
    assert t[10000:10500, 1:4] == pytest.approx(ideal["trace"][10000:10500, 1:4], abs=.35)


def test_noise_is_repeatable_and_has_the_stated_size():
    cfg = replace(CFG, duration_s=14.0)
    a, b = (simulate(cfg, Imperfections(sensor_noise=.1, seed=s))["trace"] for s in (1, 1))
    assert np.array_equal(a, b)
    wrong = a[10000:, 5] - (-38 * a[10000:, 2] - 2 * a[10000:, 1])
    assert np.std(wrong) == pytest.approx(.1 * math.hypot(38, 2), rel=.05)


def test_bad_settings_are_refused():
    for change in ({"dt_s": 0.0}, {"control_start_s": 30.0}, {"damping_gain": -1.0}, {"rho": math.nan}, {"initial_state": (1.0, 2.0)}, {"initial_state": (1.0, 2.0, math.inf)}):
        with pytest.raises(ValueError):
            replace(CFG, **change)
    for change in ({"control_limit": 0.0}, {"control_limit": math.nan}, {"update_interval_s": -1.0}, {"sensor_noise": math.inf}, {"true_rho": 0.0}):
        with pytest.raises(ValueError):
            Imperfections(**change)
    with pytest.raises(ValueError, match="multiple"):
        simulate(CFG, Imperfections(update_interval_s=.0015))


def test_command_line(tmp_path):
    command = [sys.executable, "-m", "lorenz", "--output", str(tmp_path), "--scenario"]
    subprocess.run([*command, str(ROOT / "examples/lorenz.json")], check=True, capture_output=True)
    summary = json.loads((tmp_path / "summary.json").read_text())
    assert summary["maximum_abs_control"] == pytest.approx(153.1, abs=.1) and len(summary["robustness"]) == 9
    with (tmp_path / "robustness.csv").open() as f:
        assert list(csv.DictReader(f))[-1]["time_to_one_percent_s"] == "never"
    assert len((tmp_path / "trajectory.csv").read_text().splitlines()) == 24002
    bad = tmp_path / "bad.json"
    bad.write_text('{"name": "x", "config": {"rhoo": 1}}')
    r = subprocess.run([*command, str(bad)], capture_output=True, text=True)
    assert r.returncode == 2 and "Traceback" not in r.stderr
