import csv
from dataclasses import replace
import json

import numpy as np
import pytest

from cooling_mpc import (Plant, State, _predictive_action, best_fixed_setting, compare_controllers, electric_power,
                         make_scenario, plant_step, simulate, write_results)

P = Plant()


@pytest.fixture(scope="module")
def day():
    return compare_controllers(P)


def test_temperature_step_by_hand():
    # 120 kW, fan 0.8: 3.2 kg/s, rise 120/(3.2*1.006) = 37.276 K, target 12 + 6 + 0.18*37.276.
    state, m = plant_step(State(np.full(24, 24.0)), np.full(24, 120.0), 20.0, 12.0, 0.8, P, 10.0)
    target = 18 + 0.18 * 120 / (3.2 * 1.006)
    expected = 24 + (1 - np.exp(-10 / 12)) * (target - 24)
    np.testing.assert_allclose(state.rack_inlet_c, expected)
    assert m["max_rack_inlet_c"] == pytest.approx(expected) and m["temperature_violation_c"] == 0
    hot = plant_step(State(np.full(24, 40.0)), np.full(24, 120.0), 20.0, 12.0, 0.8, P, 10.0)[1]
    assert hot["temperature_violation_c"] == pytest.approx(hot["max_rack_inlet_c"] - 27)


def test_electric_power_by_hand():
    # 2000 kW, 6 C outside, 14 C water, fan 0.5.
    m = electric_power(2000.0, 6.0, 14.0, 0.5, P)
    fan = 180 / 8
    assert m["fan_kw"] == pytest.approx(fan)
    assert m["cooling_load_kw"] == pytest.approx(2000 + fan)
    assert m["free_cooling_fraction"] == pytest.approx(0.5)
    assert m["pump_kw"] == pytest.approx(38 / 4 + 24 / 4)
    # COP limit 7 applies: 0.48 * 282.15 / 7 is far above it.
    assert m["chiller_cop"] == 7
    assert m["chiller_kw"] == pytest.approx((2000 + fan) / 2 / 7)
    assert m["facility_kw"] == pytest.approx(2000 + m["chiller_kw"] + fan + m["pump_kw"] + 55)
    warm = electric_power(2000.0, 26.0, 8.0, 1.0, P)
    assert warm["free_cooling_fraction"] == 0
    assert warm["chiller_cop"] == pytest.approx(0.48 * 276.15 / 33)
    assert electric_power(2000.0, -30.0, 14.0, 1.0, P)["free_cooling_fraction"] == pytest.approx(0.9)


def test_forecast_is_the_schedule_without_the_random_part():
    a, b = make_scenario(P, seed=1), make_scenario(P, seed=1)
    np.testing.assert_array_equal(a["rack_kw"], b["rack_kw"])
    assert a["it_kw"].mean() > 1000
    error = a["forecast_rack_kw"].sum(axis=1) / a["it_kw"] - 1
    assert 0.02 < error.std() < 0.06 and abs(error.mean()) < 0.01
    assert np.std(a["forecast_ambient_c"] - a["ambient_c"]) == pytest.approx(0.7, abs=0.15)


def test_controller_sees_only_the_forecast():
    base = simulate(P, hours=2.0)[0]
    more = simulate(P, hours=2.0, demand_factor=1.3)[0]
    # The first decision comes before any measurement, so extra demand cannot change it.
    assert base[0]["chilled_water_setpoint_c"] == more[0]["chilled_water_setpoint_c"]
    assert base[0]["fan_speed_pu"] == more[0]["fan_speed_pu"]


def one_plan(state, kw, ambient, plant=P, current=None):
    return _predictive_action(State(np.full(24, state)), np.array(kw)[:, None] * np.ones(24), np.array(ambient, float),
                              plant, 10.0, current)


def test_plan_matches_a_plain_search():
    plant = replace(P, prediction_steps=3, setting_change_cost_kwh=1.5)
    loads, ambient = [90.0, 130.0, 140.0], [14.0, 18.0, 22.0]
    settings = [(w, f) for w in P.candidate_chilled_water_c for f in P.candidate_fan_speed]
    for start in (21.0, 26.0):
        for current in (None, (12.0, 0.8)):
            best = (np.inf, None)
            for first in settings:
                for later in settings:
                    state, total = State(np.full(24, start)), 1.5 * (first != later) + 1.5 * (current is not None and first != current)
                    for k, (w, f) in enumerate((first, later, later)):
                        state, m = plant_step(state, np.full(24, loads[k]), ambient[k], w, f, plant, 10.0)
                        if m["max_rack_inlet_c"] > 27 - 0.3:
                            total = np.inf
                        total += (m["facility_kw"] + 250 * max(0, m["max_rack_inlet_c"] - 26)**2) / 6
                    best = min(best, (total, first))
            assert one_plan(start, loads, ambient, plant, current) == best[1]


def test_plan_acts_early_for_a_coming_burst():
    plant = replace(P, candidate_chilled_water_c=(8.0, 16.0), candidate_fan_speed=(0.65, 1.0), rack_thermal_time_constant_min=60.0)
    quiet, burst = [20.0] * 4, [20.0, 350.0, 350.0, 350.0]
    ambient = [20.0] * 4
    assert one_plan(25.5, quiet, ambient, plant) == (16.0, 0.65)
    assert one_plan(25.5, burst, ambient, plant) == (8.0, 0.65)
    assert one_plan(25.5, burst[:1], ambient[:1], plant) == one_plan(25.5, quiet[:1], ambient[:1], plant)


@pytest.mark.parametrize("ends_at, margin, allowed", [(26.6, 0.3, True), (26.85, 0.3, False), (26.85, 0.0, True), (27.1, 0.0, False)])
def test_cheap_setting_is_refused_when_it_ends_too_close_to_the_limit(ends_at, margin, allowed):
    # The soft penalty is made negligible, so only the hard limit can refuse the cheap setting.
    plant = replace(P, candidate_chilled_water_c=(8.0, 16.0), candidate_fan_speed=(0.65,), planning_margin_c=margin,
                    temperature_penalty_kw_per_c2=1e-6)
    keep = np.exp(-10 / 12)
    target = 16 + 6 + 0.18 * 100 / (4 * 0.65 * 1.006)
    start = (ends_at - (1 - keep) * target) / keep
    assert one_plan(start, [100.0], [20.0], plant)[0] == (16.0 if allowed else 8.0)


def test_no_safe_plan_means_full_cooling_whatever_the_list_order():
    plant = replace(P, candidate_chilled_water_c=(16.0, 8.0, 12.0), candidate_fan_speed=(1.0, 0.65))
    assert one_plan(40.0, [140.0] * 4, [20.0] * 4, plant) == (8.0, 1.0)


def test_day_stays_cool_and_saves_energy(day):
    rows, cautious_rows, mpc, cautious, fixed = day
    assert mpc["max_rack_inlet_c"] <= 27 and mpc["temperature_violation_steps"] == 0
    assert mpc["facility_energy_kwh"] < fixed["facility_energy_kwh"] < cautious["facility_energy_kwh"]
    # Most of the saving needs no controller at all.
    from_fixed = cautious["facility_energy_kwh"] - fixed["facility_energy_kwh"]
    assert 0.8 < from_fixed / (cautious["facility_energy_kwh"] - mpc["facility_energy_kwh"]) < 0.95
    assert {r["chilled_water_setpoint_c"] for r in cautious_rows} == {8.0} and {r["fan_speed_pu"] for r in cautious_rows} == {1.0}
    assert fixed["setting"] == [10.0, 0.65]


def test_summary_adds_up(day):
    rows, _, s, _, _ = day
    assert s["it_energy_kwh"] == pytest.approx(sum(r["it_kw"] for r in rows) / 6)
    assert s["facility_energy_kwh"] == pytest.approx(sum(r["facility_kw"] for r in rows) / 6)
    assert s["energy_weighted_pue"] == pytest.approx(s["facility_energy_kwh"] / s["it_energy_kwh"])
    assert s["cooling_energy_kwh"] == pytest.approx(s["facility_energy_kwh"] - s["it_energy_kwh"] - 55 * 24)
    assert s["max_rack_inlet_c"] == max(r["max_rack_inlet_c"] for r in rows)


def test_other_days_stay_cool():
    for seed in range(20, 28):
        assert simulate(P, seed=seed)[1]["temperature_violation_steps"] == 0


def test_unexpected_demand_is_corrected_after_one_step():
    rows, s = simulate(P, demand_factor=1.25)
    over = [i for i, r in enumerate(rows) if r["temperature_violation_c"] > 0]
    assert len(over) <= 1 and s["max_rack_inlet_c"] < 27.5


def test_change_cost_reduces_hunting():
    calm, restless = simulate(P)[1], simulate(replace(P, setting_change_cost_kwh=0.0))[1]
    assert calm["setting_changes"] < 0.75 * restless["setting_changes"]


def test_best_fixed_setting_can_fail():
    with pytest.raises(ValueError, match="no fixed setting"):
        best_fixed_setting(replace(P, inlet_limit_c=15.0, initial_inlet_c=14.0), 2.0)


@pytest.mark.parametrize("changes, message", [
    (dict(fan_rated_kw=float("nan")), "finite"), (dict(chiller_effectiveness=-1.0), "> 0"),
    (dict(recirculation_fraction=float("nan")), "finite"), (dict(chiller_max_cop=1.0), "reversed"),
    (dict(candidate_fan_speed=(float("nan"),)), "finite"), (dict(candidate_fan_speed=(1.2,)), "fan speeds"),
    (dict(planning_margin_c=-1.0), "negative"), (dict(prediction_steps=0), "prediction_steps")])
def test_bad_plants_are_refused(changes, message):
    with pytest.raises(ValueError, match=message):
        simulate(replace(P, **changes), hours=1.0)


@pytest.mark.parametrize("kw, message", [
    (dict(controller="unknown"), "controller"), (dict(step_minutes=7.0), "divisible"), (dict(step_minutes=float("nan")), "step_minutes"),
    (dict(demand_factor=0.0), "demand_factor")])
def test_bad_runs_are_refused(kw, message):
    with pytest.raises(ValueError, match=message):
        simulate(P, hours=1.0, **kw)


def test_written_files(tmp_path, day):
    rows, _, mpc, cautious, fixed = day
    write_results(tmp_path, rows, mpc, cautious, fixed)
    saved = list(csv.DictReader((tmp_path / "schedule.csv").read_text().splitlines()))
    assert len(saved) == 144
    summary = json.loads((tmp_path / "summary.json").read_text())
    assert summary["facility_energy_savings_vs_best_fixed_kwh"] == pytest.approx(
        fixed["facility_energy_kwh"] - mpc["facility_energy_kwh"])
    assert (tmp_path / "cooling_schedule.svg").read_text().startswith("<?xml")
