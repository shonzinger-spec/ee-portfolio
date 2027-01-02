import csv
import json
import math
import subprocess
import sys
from dataclasses import fields, replace
from pathlib import Path

import numpy as np
import pytest
from scipy.integrate import solve_ivp

from loopshape.model import (Controller, DesignConfig, PlantCase, case_metrics, check_random_plants, closed_loop_poles, controller_frequency,
                             crossings, design_controller, frequency_grid, load_scenario, plant_frequency, random_cases, settling_time,
                             shortfalls, step_response, uncertain_cases, weights, worst)

ROOT = Path(__file__).resolve().parents[1]
NAME, BASE, CFG = load_scenario(ROOT / "examples/flexible_actuator.json")
NOMINAL = PlantCase("nominal", **BASE)
OLD = Controller(22.8261, 50.1187, 1584.866)  # the design this project used to give


@pytest.fixture(scope="module")
def design():
    return design_controller(BASE, CFG)


def test_plant_and_controller_response():
    w = np.array([.5, 30.0, 110.0, 400.0])
    s = 1j * w
    expected = 30**2 / (30**2 - w**2 + 2j * .045 * 30 * w) * 110**2 / (110**2 - w**2 + 2j * .025 * 110 * w)
    assert plant_frequency(NOMINAL, s) == pytest.approx(expected)
    assert controller_frequency(Controller(2, 3, 5), s) == pytest.approx(2 * (s + 3) / (s * s + 5 * s))


def test_all_corner_plants_are_included():
    cases = uncertain_cases(BASE)
    assert len(cases) == 33 and len({c.name for c in cases}) == 33 and cases[0] == NOMINAL
    for item, spread in (("gain", .1), ("mode1_rad_s", .1), ("mode2_rad_s", .1), ("damping1", .2), ("damping2", .2)):
        values = [getattr(c, item) / BASE[item] for c in cases[1:]]
        assert sorted(np.round(values, 9)) == [round(1 - spread, 9)] * 16 + [round(1 + spread, 9)] * 16
    many = random_cases(BASE, 400, 1)
    for item, spread in (("gain", .1), ("damping2", .2)):
        values = np.array([getattr(c, item) / BASE[item] for c in many])
        assert 1 - spread <= values.min() < 1 - .95 * spread and 1 + .95 * spread < values.max() <= 1 + spread
    with pytest.raises(ValueError, match="exactly"):
        uncertain_cases({"gain": 1.0})


def test_poles_match_the_return_difference():
    c = Controller(.5, 20, 9)
    poles = closed_loop_poles(NOMINAL, c)
    assert len(poles) == 6
    for p in poles:
        assert plant_frequency(NOMINAL, np.array([p])) * controller_frequency(c, np.array([p])) == pytest.approx(-1, abs=1e-6)


def test_margins_of_textbook_loops():
    w = np.geomspace(.01, 100, 4000)
    s = 1j * w
    unity, real = crossings(w, 2 / (s * (s + 1) * (.25 * s + 1)))  # crosses -180 at 2 rad/s with size 2 / 5
    assert real == [pytest.approx((2, 20 * math.log10(2.5)), rel=1e-4)]
    f = unity[0][0]
    assert abs(2 / (1j * f * (1j * f + 1) * (.25j * f + 1))) == pytest.approx(1, abs=1e-4)
    assert unity[0][1] == pytest.approx(90 - math.degrees(math.atan(f) + math.atan(.25 * f)), abs=.01)
    unity, real = crossings(w, 20 / (s * (s + 1) * (.25 * s + 1)))
    assert real[0][1] == pytest.approx(-20 * math.log10(4), rel=1e-4) and unity[0][1] < 0
    lag = 1.5 * np.exp(-s) / (s + 1)  # a delay crosses many times, every second time at -180 degrees
    assert len(crossings(w[w < 20], lag[w < 20])[1]) == 3


def test_margins_agree_with_the_poles():
    """Raising the gain by exactly the gain margin brings the loop to the edge of stability."""
    for case in uncertain_cases(BASE)[::5]:
        for c in (OLD, Controller(.05, 300, 10)):
            factor = 10 ** (case_metrics(case, c, CFG)["gain_margin_db"] / 20)
            for share, stable in ((.99, True), (1.01, False)):
                m = case_metrics(replace(case, gain=case.gain * factor * share), c, CFG)
                assert m["stable"] is stable and (m["gain_margin_db"] > 0) is stable


def test_narrow_peaks_are_not_missed():
    dense = np.unique(np.r_[np.geomspace(.02, 2000, 20000), np.linspace(20, 40, 40000), np.linspace(90, 130, 40000)])
    for case in uncertain_cases(BASE):
        coarse, fine = case_metrics(case, OLD, CFG), case_metrics(case, OLD, CFG, grid=dense)
        for key in ("sensitivity_peak", "weighted_sensitivity", "weighted_complementary", "weighted_control"):
            assert coarse[key] == pytest.approx(fine[key], rel=.005)
        assert coarse["gain_margin_db"] == pytest.approx(fine["gain_margin_db"], abs=.03)
    assert worst([case_metrics(c, OLD, CFG) for c in uncertain_cases(BASE)])["sensitivity_peak"] > 1.84
    grid = frequency_grid(NOMINAL, CFG)
    assert np.all(np.diff(grid) > 0) and grid[0] == pytest.approx(.02) and grid[-1] == pytest.approx(2000)


def test_metrics_follow_their_definitions():
    c, w = Controller(.05, 300, 10), frequency_grid(NOMINAL, CFG)
    s = 1j * w
    k = controller_frequency(c, s)
    loop = plant_frequency(NOMINAL, s) * k
    m = case_metrics(NOMINAL, c, CFG)
    ws = np.abs((s / 2 + 2.6) / (s + .0026))
    assert m["sensitivity_peak"] == pytest.approx(np.max(1 / np.abs(1 + loop)))
    assert m["weighted_sensitivity"] == pytest.approx(np.max(ws / np.abs(1 + loop)))
    assert m["weighted_complementary"] == pytest.approx(np.max(np.abs((s / 20 + 1) / (s / 200 + 1) * loop / (1 + loop))))
    assert m["weighted_control"] == pytest.approx(np.max(.03 * np.abs(k / (1 + loop))))


def test_weights_scale_with_the_target():
    for target in (1.0, 8.0):
        cfg = replace(CFG, target_bandwidth_rad_s=target, frequency_min_rad_s=.001)
        ws, wt, _ = weights(cfg, 1j * np.array([1e6, 0.0]) * target)
        assert ws[0] == pytest.approx(.5) and ws[1] == pytest.approx(1000) and wt[1] == 1 and wt[0] == pytest.approx(10)
        assert weights(cfg, 1j * np.array([.7 * target]))[0] == pytest.approx(weights(CFG, 1j * np.array([.7 * 4]))[0])


def test_design_meets_its_requirements(design):
    w = design["worst"]
    assert design["constraints_met"] and design["missed"] == [] and design["optimizer_success"] and design["at_search_limit"] == []
    assert w["phase_margin_deg"] > 60 and w["gain_margin_db"] > 12 and w["sensitivity_peak"] < 1.6
    assert w["crossover_min_rad_s"] >= 2.6 and w["crossover_max_rad_s"] <= 6 and design["weights_met"] == (w["weighted_norm"] <= 1)
    assert w["weighted_norm"] < 1.01 and len(design["metrics"]) == 33 and all(m["stable"] for m in design["metrics"])
    # No small change of the controller does better.
    c = design["controller"]
    for change in (.97, 1.03):
        other = worst([case_metrics(case, replace(c, gain=c.gain * change), CFG) for case in design["cases"]])
        assert other["weighted_norm"] > w["weighted_norm"] - 1e-3 or shortfalls(other, CFG)


def test_design_holds_for_plants_it_has_not_seen(design):
    r = check_random_plants(BASE, design["controller"], CFG, 300)
    assert r["plants"] == 300 and r["unstable"] == 0 and r["missed"] == [] and r["sensitivity_peak"] <= 1.005 * design["worst"]["sensitivity_peak"]
    wild = check_random_plants(BASE, Controller(200.0, 50, 1584), CFG, 20)
    assert wild["unstable"] == 20 and "gain margin" in wild["missed"]


def test_too_much_is_reported_as_missed():
    d = design_controller(BASE, replace(CFG, target_bandwidth_rad_s=12.0, max_iterations=10))
    assert not d["constraints_met"] and "speed" in d["missed"]


def test_worst_picks_the_least_favorable_plant_for_each_figure():
    keys = ("phase_margin_deg", "gain_margin_db", "sensitivity_peak", "crossover_rad_s", "last_crossover_rad_s",
            "weighted_sensitivity", "weighted_complementary", "weighted_control")
    a, b = (dict(zip(keys, values)) for values in ((50, 9, 1.5, 3, 4, .7, .2, .1), (60, 8, 1.4, 2, 5, .3, .9, .4)))
    expected = {"phase_margin_deg": 50, "gain_margin_db": 8, "sensitivity_peak": 1.5, "crossover_min_rad_s": 2, "crossover_max_rad_s": 5, "weighted_norm": .9}
    assert worst([a, b]) == worst([b, a]) == expected


def test_shortfalls():
    good = {"phase_margin_deg": 45.0, "gain_margin_db": 6.0, "sensitivity_peak": 2.0, "crossover_min_rad_s": 2.6, "crossover_max_rad_s": 6.0}
    assert shortfalls(good, CFG) == {}
    for key, bad, name, size in (("phase_margin_deg", 36.0, "phase margin", .2), ("gain_margin_db", 3.0, "gain margin", .5), ("sensitivity_peak", 2.5, "sensitivity peak", .25),
                                 ("crossover_min_rad_s", 1.3, "speed", .5), ("crossover_max_rad_s", 9.0, "crossover too high", .5)):
        assert shortfalls({**good, key: bad}, CFG) == {name: pytest.approx(size)}


def test_step_response_against_a_separate_solver():
    c = Controller(.05, 300, 10)
    t, y = step_response(NOMINAL, c, 3.0, 301)

    def f(_, x):  # two resonances in a row, then the controller as two integrators
        q1, v1, q2, v2, i, h = x
        e = 1 - q2
        u = .05 * (h + 300 * i)
        return [v1, 900 * (u - q1) - 2.7 * v1, v2, 12100 * (q1 - q2) - 5.5 * v2, h, e - 10 * h]

    exact = solve_ivp(f, (0, 3), np.zeros(6), t_eval=t, rtol=1e-9, atol=1e-11, method="Radau").y[2]
    assert y == pytest.approx(exact, abs=1e-5)


def test_settling_time():
    t = np.arange(6.0)
    assert settling_time(t, np.array([0, .5, 1.1, .99, 1.01, 1])) == 3
    assert settling_time(t, np.array([0, .5, 1, 1, 1, .9])) is None and settling_time(t, np.ones(6)) == 0


def test_bad_settings_are_refused():
    for item in fields(DesignConfig):
        with pytest.raises(ValueError, match=item.name):
            replace(CFG, **{item.name: math.nan})
    for change in ({"target_bandwidth_rad_s": 0.0}, {"sensitivity_peak_max": 1.0}, {"frequency_min_rad_s": 1.0}, {"frequency_max_rad_s": 50.0},
                   {"frequency_points": 50}, {"max_iterations": 0}, {"phase_margin_min_deg": -1.0}):
        with pytest.raises(ValueError):
            replace(CFG, **change)
    for change in ({"gain": 0.0}, {"damping1": 1.0}, {"mode2_rad_s": math.inf}):
        with pytest.raises(ValueError, match=next(iter(change))):
            replace(NOMINAL, **change)
    with pytest.raises(ValueError, match="positive"):
        Controller(1, 0, 1)


def test_command_line(tmp_path, design):
    command = [sys.executable, "-m", "loopshape", "--output", str(tmp_path), "--scenario"]
    subprocess.run([*command, str(ROOT / "examples/flexible_actuator.json")], check=True, capture_output=True)
    summary = json.loads((tmp_path / "summary.json").read_text())
    assert summary["constraints_met"] and summary["controller"]["gain"] == pytest.approx(design["controller"].gain)
    assert summary["nominal_step_2pct_settling_time_s"] < 1.3 and summary["slowest_2pct_settling_time_s"] < 2.5
    with (tmp_path / "nominal_step.csv").open() as f:
        rows = list(csv.DictReader(f))
    assert float(rows[-1]["output"]) == pytest.approx(1, abs=1e-3)
    assert all(float(r["lowest_of_corner_plants"]) <= float(r["output"]) <= float(r["highest_of_corner_plants"]) for r in rows)
    assert len((tmp_path / "robust_cases.csv").read_text().splitlines()) == 34
    with (tmp_path / "frequency_response.csv").open() as f:
        peak = max(float(r["worst_sensitivity_magnitude"]) for r in csv.DictReader(f))
    assert peak == pytest.approx(design["worst"]["sensitivity_peak"], rel=.01)
    assert (tmp_path / "overview.png").read_bytes().startswith(b"\x89PNG")
    bad = tmp_path / "bad.json"
    bad.write_text('{"name": "x", "plant": {"gain": 1}}')
    r = subprocess.run([*command, str(bad)], capture_output=True, text=True)
    assert r.returncode == 2 and "Traceback" not in r.stderr
