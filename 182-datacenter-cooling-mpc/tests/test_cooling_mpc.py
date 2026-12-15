import csv
import json

import numpy as np
import pytest

from cooling_mpc import Plant, State, compare_controllers, make_scenario, plant_step, simulate, write_results


def test_scenario_is_reproducible_and_multi_megawatt():
    plant = Plant()
    a = make_scenario(plant, hours=2.0, seed=18)
    b = make_scenario(plant, hours=2.0, seed=18)
    assert a["rack_kw"].shape == (12, plant.rack_count)
    assert np.array_equal(a["rack_kw"], b["rack_kw"])
    assert float(np.mean(a["it_kw"])) > 1_000.0


def test_cold_ambient_increases_economizer_share_and_reduces_chiller_load():
    plant = Plant()
    initial = State(np.full(plant.rack_count, 24.0))
    loads = np.full(plant.rack_count, 100.0)
    _, cold = plant_step(initial, loads, 2.0, 14.0, 0.9, plant, 10.0)
    _, warm = plant_step(initial, loads, 30.0, 14.0, 0.9, plant, 10.0)
    assert cold["free_cooling_fraction"] > warm["free_cooling_fraction"]
    assert cold["chiller_kw"] < warm["chiller_kw"]


def test_more_airflow_reduces_rack_inlet_temperature_but_uses_more_fan_power():
    plant = Plant()
    initial = State(np.full(plant.rack_count, 26.0))
    loads = np.full(plant.rack_count, 140.0)
    _, low = plant_step(initial, loads, 25.0, 14.0, 0.65, plant, 10.0)
    _, high = plant_step(initial, loads, 25.0, 14.0, 1.0, plant, 10.0)
    assert high["max_rack_inlet_c"] < low["max_rack_inlet_c"]
    assert high["fan_kw"] > low["fan_kw"]


def test_predictive_controller_respects_temperature_screen_and_beats_conservative_case():
    mpc_rows, _, mpc, baseline = compare_controllers(hours=4.0, step_minutes=10.0, seed=7)
    assert len(mpc_rows) == mpc["steps"] == 24
    assert mpc["max_rack_inlet_c"] <= Plant().inlet_limit_c
    assert mpc["temperature_violation_steps"] == 0
    assert mpc["facility_energy_kwh"] < baseline["facility_energy_kwh"]
    assert mpc["energy_weighted_pue"] == pytest.approx(mpc["facility_energy_kwh"] / mpc["it_energy_kwh"])


def test_invalid_controller_and_non_divisible_duration_fail():
    with pytest.raises(ValueError, match="controller must be"):
        simulate(hours=1.0, controller="unknown")
    with pytest.raises(ValueError, match="divisible"):
        simulate(hours=1.0, step_minutes=7.0)
    with pytest.raises(ValueError, match="candidate fan speeds"):
        simulate(plant=Plant(candidate_fan_speed=(float("nan"),)), hours=1.0)


def test_result_writer_emits_parseable_outputs(tmp_path):
    rows, _, mpc, baseline = compare_controllers(hours=2.0, step_minutes=10.0, seed=9)
    write_results(tmp_path, rows, mpc, baseline)
    with (tmp_path / "schedule.csv").open(newline="", encoding="utf-8") as stream:
        assert len(list(csv.DictReader(stream))) == len(rows)
    summary = json.loads((tmp_path / "summary.json").read_text(encoding="utf-8"))
    assert summary["mpc"]["steps"] == len(rows)
    assert (tmp_path / "cooling_schedule.svg").read_text(encoding="utf-8").startswith("<?xml")
