from dataclasses import replace
import csv
import itertools
import json
import math
from pathlib import Path
import subprocess
import sys

import numpy as np
import pytest

from dcpue.model import (InfeasiblePlantError, PlantConfig, best_path, chiller_cop, enumerate_candidates,
                         load_profile, operating_point, optimize_profile, switching_cost, wet_bulb_stull)

ROOT = Path(__file__).resolve().parents[1]
P = PlantConfig()


@pytest.fixture(scope="module")
def profile():
    return load_profile(ROOT / "data/example_profile.csv")


@pytest.fixture(scope="module")
def plan(profile):
    return optimize_profile(profile)


def psychrometric_wet_bulb(t, rh):
    """Solve the standard wet-bulb energy balance at sea level."""
    saturation = lambda x: 6.112 * math.exp(17.62 * x / (243.12 + x))
    vapor, low, high = rh / 100 * saturation(t), -40.0, t
    for _ in range(60):
        middle = (low + high) / 2
        excess = saturation(middle) - 6.62e-4 * 1013.25 * (t - middle) - vapor
        low, high = (low, middle) if excess > 0 else (middle, high)
    return low


@pytest.mark.parametrize("t, rh", [(5, 50), (20, 50), (20, 80), (30, 30), (38, 75)])
def test_wet_bulb_matches_the_psychrometric_balance(t, rh):
    assert wet_bulb_stull(t, rh) == pytest.approx(psychrometric_wet_bulb(t, rh), abs=.9)


def test_wet_bulb_reproduces_the_published_example():
    assert wet_bulb_stull(20, 50) == pytest.approx(13.7, abs=.05)


def test_wet_bulb_range_is_checked():
    for t, rh in ((20, 100), (60, 50), (math.nan, 50)):
        with pytest.raises(ValueError, match="range"):
            wet_bulb_stull(t, rh)


def test_cold_hour_by_hand():
    # 900 kW: 18 kW of losses, 918 kW of heat, 11.016 kW chilled-water pump, 3.672 kW economizer pump.
    c = operating_point(900.0, 6.0, 2, .5, 0, P)
    rejected = 918 + 11.016 + 3.672
    assert c["tower_heat_rejection_kw"] == pytest.approx(rejected)
    assert c["tower_approach_c"] == pytest.approx(4.5 * rejected / (2 * 900 * .5))
    assert c["tower_water_c"] == pytest.approx(6 + c["tower_approach_c"])
    assert c["fan_power_kw"] == pytest.approx(2 * 18 / 8) and c["chiller_power_kw"] == 0
    assert c["cooling_power_kw"] == pytest.approx(4.5 + 11.016 + 3.672)
    assert c["pue"] == pytest.approx((900 + 18 + 19.188) / 900)
    assert c["mode"] == "FULL_ECONOMIZER" and c["economizer_load_kw"] == pytest.approx(918)


def test_partly_cold_hour_shares_the_work():
    c = operating_point(1000.0, 15.0, 3, .8, 1, P)
    # Return water at 28 C is cooled to 2 C above tower water; chillers finish the way to 18 C.
    share = (28 - c["tower_water_c"] - 2) / 10
    assert .5 < share < 1
    assert c["economizer_load_kw"] == pytest.approx(1020 * share, rel=1e-6)
    assert c["mechanical_cooling_load_kw"] == pytest.approx(1020 * (1 - share), rel=1e-6)
    assert c["chiller_power_kw"] == pytest.approx(c["mechanical_cooling_load_kw"] / c["chiller_cop"])
    pumps = .012 * 1020 + .01 * (c["mechanical_cooling_load_kw"] + c["chiller_power_kw"]) + .004 * c["economizer_load_kw"]
    assert c["pump_power_kw"] == pytest.approx(pumps)
    assert c["tower_heat_rejection_kw"] == pytest.approx(1020 + c["chiller_power_kw"] + pumps)
    assert c["tower_approach_c"] == pytest.approx(4.5 * c["tower_heat_rejection_kw"] / (3 * 900 * .8), rel=1e-6)
    assert c["mode"] == "INTEGRATED_ECONOMIZER"


def test_warmer_return_water_makes_more_use_of_outside_air():
    at = lambda back: operating_point(1000.0, 15.0, 3, .8, 1, replace(P, chw_return_c=back))["economizer_load_kw"]
    assert at(24.0) < at(28.0) < at(34.0)


def test_chiller_efficiency_by_hand():
    # Evaporator 15 C, condenser 24 + 8 = 32 C: 0.38 * 288.15 / 17, at 80% load.
    assert chiller_cop(24.0, .8, P) == pytest.approx(.38 * 288.15 / 17 * .98)
    assert chiller_cop(5.0, 1.0, P) == 8 and chiller_cop(80.0, 1.0, P) == 2
    assert chiller_cop(24.0, .8, replace(P, chw_supply_c=10.0)) < chiller_cop(24.0, .8, P)


def test_running_chillers_keep_their_smallest_load():
    # Cold enough for outside air alone, but one chiller must take 15% of 700 kW.
    c = operating_point(1000.0, 6.0, 3, .6, 1, P)
    assert c["mechanical_cooling_load_kw"] == pytest.approx(105) and c["economizer_load_kw"] == pytest.approx(915)
    assert operating_point(100.0, 20.0, 3, 1.0, 1, P) is None


def test_limits_reject_settings():
    assert operating_point(1000.0, 25.0, 3, 1.0, 1, P) is None  # one 700 kW chiller for 1020 kW
    assert operating_point(1000.0, 25.0, 3, 1.0, 2, P)
    assert operating_point(1000.0, -5.0, 1, .5, 0, P)
    assert operating_point(1000.0, -5.0, 1, .4, 0, P) is None  # tower approach above 12 C
    assert operating_point(10.0, 5.0, 3, 1.0, 0, P)["tower_approach_c"] == 1.5
    with pytest.raises(InfeasiblePlantError):
        enumerate_candidates(1000.0, 25.0, replace(P, chillers=1))


def test_without_economizer_chillers_do_everything():
    for c in enumerate_candidates(1000.0, 5.0, replace(P, economizer_enabled=False)):
        assert c["economizer_load_kw"] == 0 and c["mechanical_cooling_load_kw"] == pytest.approx(1020)


def test_every_candidate_balances():
    for load, wb in itertools.product((400.0, 1000.0, 1900.0), (-5.0, 9.0, 17.0, 26.0)):
        choices = enumerate_candidates(load, wb)
        assert len({(c["tower_cells"], c["tower_speed"], c["chiller_count"]) for c in choices}) == len(choices)
        for c in choices:
            assert c["economizer_load_kw"] + c["mechanical_cooling_load_kw"] == pytest.approx(1.02 * load)
            assert c["mechanical_cooling_load_kw"] <= 700 * c["chiller_count"] + .01
            assert c["cooling_power_kw"] == pytest.approx(c["fan_power_kw"] + c["chiller_power_kw"] + c["pump_power_kw"])


def test_plan_matches_trying_every_path():
    plant = replace(P, tower_cells=2, chillers=2, tower_speeds=(.6, 1.0), transition_chiller_penalty_kwh=12.0,
                    transition_tower_penalty_kwh=2.0, transition_speed_penalty_kwh_per_01=1.0)
    candidates = [enumerate_candidates(l, w, plant) for l, w in ((900, 12), (1000, 17), (800, 11), (950, 16))]
    for interval in (1.0, 4.0, .05, .25):
        cost = lambda path: sum(c["cooling_power_kw"] for c in path) * interval + switching_cost(path, plant)
        every = min(cost(path) for path in itertools.product(*candidates))
        assert cost(best_path(candidates, interval, plant)) == pytest.approx(every)
    greedy = [min(hour, key=lambda c: c["cooling_power_kw"]) for hour in candidates]
    assert cost(greedy) > every + .1


def test_switching_cost_by_hand():
    a = {"chiller_count": 0, "tower_cells": 3, "tower_speed": .5}
    b = {"chiller_count": 2, "tower_cells": 2, "tower_speed": .7}
    assert switching_cost([a, b, b], P) == pytest.approx(2 * 3 + 1.5 + .5)


def test_summary_adds_up(profile, plan):
    s, d = plan["summary"], plan["dispatch"]
    assert len(d) == s["hours"] == 48
    assert s["it_energy_kwh"] == pytest.approx(profile["it_load_kw"].sum())
    assert s["cooling_energy_kwh"] == pytest.approx(sum(c["cooling_power_kw"] for c in d))
    assert s["facility_energy_kwh"] == pytest.approx(sum(c["pue"] * it for c, it in zip(d, profile["it_load_kw"])))
    assert s["average_pue"] == pytest.approx(s["facility_energy_kwh"] / s["it_energy_kwh"])
    assert sum(s["mode_hours"].values()) == 48


def test_comparisons(plan):
    s = plan["summary"]
    total = s["cooling_energy_kwh"] + s["switching_penalty_kwh"]
    alone = s["each_hour_alone_cooling_energy_kwh"] + s["each_hour_alone_switching_penalty_kwh"]
    # Looking ahead is worth very little here, and a good fixed tower setting gives most of the result.
    assert 0 <= alone - total < 15
    assert s["cooling_energy_kwh"] < s["fixed_tower_cooling_energy_kwh"] < 1.15 * s["cooling_energy_kwh"]
    assert s["no_economizer_cooling_energy_kwh"] > 3 * s["cooling_energy_kwh"]
    assert s["cooling_energy_savings_vs_no_economizer_pct"] == pytest.approx(
        100 * (1 - s["cooling_energy_kwh"] / s["no_economizer_cooling_energy_kwh"]))


def test_half_hour_steps_count_half(profile):
    half = {k: v[:10] for k, v in profile.items()}
    half["time_h"] = half["time_h"] / 2
    s = optimize_profile(half)["summary"]
    assert s["it_energy_kwh"] == pytest.approx(profile["it_load_kw"][:10].sum() / 2) and sum(s["mode_hours"].values()) == 5


@pytest.mark.parametrize("name", [k for k in vars(P) if k not in ("tower_speeds", "economizer_enabled")])
def test_every_setting_refuses_a_missing_value(name):
    with pytest.raises(ValueError, match="finite"):
        enumerate_candidates(1000.0, 10.0, replace(P, **{name: math.nan}))


@pytest.mark.parametrize("changes, message", [
    (dict(chw_pump_fraction=-.1), "negative"), (dict(transition_chiller_penalty_kwh=-1.0), "negative"), (dict(chw_return_c=18.0), "warmer"),
    (dict(tower_cells=1.5), "whole number"), (dict(tower_speeds=(1.2,)), "speeds"), (dict(tower_speeds=(math.nan,)), "finite"),
    (dict(tower_min_approach_c=6.0), "in order"), (dict(chiller_cop_max=1.0), "reversed"), (dict(chiller_min_plr=0.0), "PLR"), (dict(chiller_capacity_kw=0.0), "positive")])
def test_bad_plants_are_refused(changes, message):
    with pytest.raises(ValueError, match=message):
        enumerate_candidates(1000.0, 10.0, replace(P, **changes))


def test_bad_forecasts_are_refused(tmp_path, profile):
    header = "time_h,it_load_kw,dry_bulb_c,relative_humidity_pct\n"
    for text in (header, header + "0,900,10,\n", header + "0,900,10,nan\n", header + "1,900,10,50\n0,900,10,50\n", header + "0,-5,10,50\n"):
        (tmp_path / "p.csv").write_text(text)
        with pytest.raises(ValueError):
            load_profile(tmp_path / "p.csv")
    with pytest.raises(ValueError, match="regular"):
        optimize_profile({"time_h": [0, 1, 3], "it_load_kw": [900.0] * 3, "wet_bulb_c": [10.0] * 3})
    with pytest.raises(ValueError, match="finite"):
        optimize_profile({"time_h": [0, 1], "it_load_kw": [900.0, math.nan], "wet_bulb_c": [10.0] * 2})


def test_command_line(tmp_path):
    subprocess.run([sys.executable, "-m", "dcpue", "--profile", str(ROOT / "data/example_profile.csv"), "--out", str(tmp_path)],
                   cwd=ROOT, check=True, capture_output=True)
    rows = list(csv.DictReader((tmp_path / "dispatch.csv").open()))
    assert len(rows) == 48 and float(rows[0]["pue"]) == pytest.approx(1.039, abs=.002)
    assert json.loads((tmp_path / "summary.json").read_text())["hours"] == 48 and (tmp_path / "pue_dispatch.png").exists()
