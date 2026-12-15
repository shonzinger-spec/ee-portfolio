from __future__ import annotations

import json
from dataclasses import replace

import pytest

from battery_sizer import (
    BatteryConfig,
    LoadStep,
    rate_capacity_factor_h,
    run_case,
    simulate_bus,
    size_battery,
    validate,
    write_outputs,
)


def mini_case() -> tuple[BatteryConfig, tuple[LoadStep, ...]]:
    cfg = replace(
        BatteryConfig(),
        discharge_duration_h=1.0,
        simulation_step_s=5.0,
        candidate_capacity_ah=(50, 75, 100, 150, 200, 300),
    )
    steps = (
        LoadStep(0.0, 10.0, "continuous controls"),
        LoadStep(1800.0, 20.0, "momentary valve run"),
        LoadStep(1860.0, -20.0, "valve run ends"),
    )
    return cfg, steps


def test_rate_capacity_factor_grows_with_discharge_duration() -> None:
    cfg = BatteryConfig()
    assert rate_capacity_factor_h(8 * 3600, cfg) == pytest.approx(8.0)
    assert rate_capacity_factor_h(3600, cfg) < rate_capacity_factor_h(8 * 3600, cfg)
    assert rate_capacity_factor_h(0, cfg) == 0


def test_sizing_increases_with_load_and_correction_factors() -> None:
    cfg, steps = mini_case()
    base = size_battery(cfg, steps)
    larger_load = size_battery(cfg, (steps[0], LoadStep(1800, 25, "larger load"), steps[2]))
    colder = size_battery(replace(cfg, temperature_factor=1.25), steps)
    assert base["required_rated_capacity_ah"] > base["uncorrected_capacity_ah"]
    assert larger_load["required_rated_capacity_ah"] > base["required_rated_capacity_ah"]
    assert colder["required_rated_capacity_ah"] > base["required_rated_capacity_ah"]
    assert base["selected_candidate_capacity_ah"] in cfg.candidate_capacity_ah


def test_transient_soc_accounting_and_cable_voltage_drop() -> None:
    cfg, steps = mini_case()
    sized = size_battery(cfg, steps)
    rows, nominal = simulate_bus(cfg, steps, sized["selected_candidate_capacity_ah"])
    _, high_resistance = simulate_bus(replace(cfg, cable_resistance_ohm=0.20), steps, sized["selected_candidate_capacity_ah"])
    expected_soc = cfg.initial_soc - nominal["discharged_capacity_ah"] / nominal["effective_end_of_life_capacity_ah"]
    assert nominal["final_state_of_charge"] == pytest.approx(expected_soc)
    assert nominal["minimum_bus_voltage_v"] < cfg.cell_count * cfg.cell_full_voltage_v
    assert high_resistance["minimum_bus_voltage_v"] < nominal["minimum_bus_voltage_v"]
    assert rows[-1]["time_s"] == pytest.approx(3600)
    assert nominal["minimum_bus_voltage_time_s"] >= 0


def test_end_to_end_outputs_and_screen_fields(tmp_path) -> None:
    cfg, steps = mini_case()
    rows, summary = run_case(cfg, steps)
    out = tmp_path / "demo"
    write_outputs(out, rows, summary)
    assert (out / "transient.csv").exists()
    assert (out / "bus_voltage.svg").exists()
    saved = json.loads((out / "summary.json").read_text())
    assert saved["sizing"]["selected_candidate_capacity_ah"] >= saved["sizing"]["required_rated_capacity_ah"]
    assert isinstance(saved["transient"]["voltage_screen_pass"], bool)


def test_invalid_duty_and_candidate_range_are_rejected() -> None:
    cfg, steps = mini_case()
    with pytest.raises(ValueError, match="start with a load step"):
        validate(cfg, steps[1:])
    with pytest.raises(ValueError, match="exceeds largest listed candidate"):
        size_battery(replace(cfg, candidate_capacity_ah=(10, 20)), steps)
