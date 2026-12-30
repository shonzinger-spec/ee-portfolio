from __future__ import annotations

import json
import math
from dataclasses import replace

import pytest

from battery_sizer import (BatteryConfig, LoadStep, default_duty, main, rate_capacity_factor_h, run_case,
                           simulate_bus, size_battery, validate, write_outputs)

C = BatteryConfig()
HOUR = 3600.0
FINE = tuple(float(x) for x in range(50, 1501, 5))


def surge(amps: float, base: float = 20.0) -> tuple[LoadStep, ...]:
    """A steady load, then a surge for the last minute of the eight hours."""
    return (LoadStep(0.0, base, "steady"), LoadStep(8 * HOUR - 60, amps, "surge"))


def need(steps, config=C) -> float:
    return size_battery(replace(config, candidate_capacity_ah=(1e6,)), steps)["uncorrected_capacity_ah"]


def test_rate_factor_follows_peukert_down_to_the_highest_rate() -> None:
    assert rate_capacity_factor_h(8 * HOUR, C) == pytest.approx(8.0)
    assert rate_capacity_factor_h(2 * HOUR, C) == pytest.approx(8 * .25 ** (1 / 1.2))
    assert rate_capacity_factor_h(0, C) == 0
    for seconds in (1, 60, 600):
        assert rate_capacity_factor_h(seconds, C) == pytest.approx(1 / 1.2)
    times = [1, 60, 600, 1800, 1908, 2000, HOUR, 8 * HOUR]
    factors = [rate_capacity_factor_h(t, C) for t in times]
    assert factors == sorted(factors)


def test_constant_load_matches_hand_calculation() -> None:
    assert need((LoadStep(0, 30, "a"),)) == pytest.approx(240)
    assert need((LoadStep(0, 30, "a"),), replace(C, discharge_duration_h=4.0)) == pytest.approx(30 * 8 * .5 ** (1 / 1.2))


def test_sections_match_hand_calculation() -> None:
    k = lambda hours: max(8 * (hours / 8) ** (1 / 1.2), 1 / 1.2)
    early = (LoadStep(0, 100, "a"), LoadStep(HOUR, -98, "b"))
    assert need(early) == pytest.approx(max(100 * k(1), 100 * k(8) - 98 * k(7)))
    result = size_battery(replace(C, candidate_capacity_ah=(1e6,)), early)
    assert result["limiting_section_end_s"] == HOUR, "the heavy first hour sets the size, not the whole duty"
    assert need(surge(200)) == pytest.approx(20 * 8 + 200 / 1.2)


def test_correction_factors_multiply() -> None:
    result = size_battery(C, default_duty())
    assert result["required_rated_capacity_ah"] == pytest.approx(result["uncorrected_capacity_ah"] * 1.25 * 1.1 * 1.1)
    half = size_battery(replace(C, initial_soc=.5), default_duty())
    assert half["required_rated_capacity_ah"] == pytest.approx(2 * result["required_rated_capacity_ah"])


def test_candidate_is_never_below_the_requirement() -> None:
    exact = size_battery(replace(C, candidate_capacity_ah=(1e6,)), default_duty())["required_rated_capacity_ah"]
    config = replace(C, candidate_capacity_ah=(exact * .999, exact, exact * 1.1))
    assert size_battery(config, default_duty())["capacity_based_candidate_ah"] == exact


def test_voltage_after_a_long_steady_load_matches_hand_calculation() -> None:
    config = replace(C, simulation_step_s=5.0)
    rows, summary = simulate_bus(config, (LoadStep(0, 20, "a"),), 250)
    soc = 1 - 20 * 8 / (250 / 1.25 / 1.1)
    open_circuit = 60 * (1.75 + .38 * soc ** .45)
    string = 60 * (.0004 + .0002) * 1.25 * 1.3
    assert summary["final_state_of_charge"] == pytest.approx(soc, abs=1e-6)
    assert rows[-1]["bus_voltage_v"] == pytest.approx(open_circuit - 20 * (string + .010), abs=.01)
    assert rows[-1]["polarization_v"] == pytest.approx(20 * 60 * .0002 * 1.25 * 1.3, rel=1e-3)
    assert summary["discharged_capacity_ah"] == pytest.approx(160)


def test_larger_battery_has_less_resistance() -> None:
    drop = {}
    for capacity in (250, 500):
        rows, _ = simulate_bus(C, surge(300), capacity)
        before, after = rows[-62], rows[-58]
        drop[capacity] = before["battery_terminal_v"] - after["battery_terminal_v"]
    assert drop[250] == pytest.approx(300 * 60 * .0004 * 1.25 * 1.3 * (1 + .5 * (1 - math.exp(-2.5 / 12))), rel=.05)
    assert drop[500] == pytest.approx(drop[250] / 2, rel=.05)


@pytest.mark.parametrize("amps", [0.0, 50.0, 200.0, 400.0])
def test_selected_battery_always_passes_its_own_voltage_check(amps) -> None:
    config = replace(C, candidate_capacity_ah=FINE)
    steps = surge(amps) if amps else default_duty()
    _, summary = run_case(config, steps)
    sizing, transient = summary["sizing"], summary["transient"]
    selected = sizing["selected_candidate_capacity_ah"]
    assert transient["voltage_screen_pass"] and transient["minimum_bus_voltage_v"] >= 105
    assert selected >= sizing["required_rated_capacity_ah"]
    if sizing["selection_set_by"] == "voltage":
        assert not simulate_bus(config, steps, selected - 5)[1]["voltage_screen_pass"], "a smaller one would have done"


def test_voltage_can_set_the_size() -> None:
    _, summary = run_case(replace(C, candidate_capacity_ah=FINE, cable_resistance_ohm=.045), surge(300))
    assert summary["sizing"]["selection_set_by"] == "voltage"
    assert summary["sizing"]["selected_candidate_capacity_ah"] > summary["sizing"]["capacity_based_candidate_ah"]
    assert [c["voltage_screen_pass"] for c in summary["sizing"]["voltage_checks"]][-2:] == [False, True]


def test_unsolvable_duty_is_an_error() -> None:
    with pytest.raises(ValueError, match="no listed candidate keeps the bus above 105.0 V"):
        run_case(replace(C, cable_resistance_ohm=.2), surge(300))
    with pytest.raises(ValueError, match="exceeds largest listed candidate"):
        size_battery(replace(C, candidate_capacity_ah=(10, 20)), default_duty())


def test_empty_battery_fails_the_screen() -> None:
    config = replace(C, cell_resistance_ohm=0.0, cell_polarization_resistance_ohm=0.0, cable_resistance_ohm=0.0)
    _, summary = simulate_bus(config, (LoadStep(0, 20, "a"),), 100)
    assert summary["final_state_of_charge"] == 0
    assert not summary["voltage_screen_pass"]


@pytest.mark.parametrize("step", [5.0, 20.0, 60.0])
def test_result_does_not_depend_on_the_step(step) -> None:
    base = run_case()[1]["transient"]["minimum_bus_voltage_v"]
    assert run_case(replace(C, simulation_step_s=step))[1]["transient"]["minimum_bus_voltage_v"] == pytest.approx(base, abs=.05)


def test_end_to_end_outputs(tmp_path) -> None:
    rows, summary = run_case()
    write_outputs(tmp_path / "demo", rows, summary)
    saved = json.loads((tmp_path / "demo" / "summary.json").read_text())
    assert saved["sizing"]["selected_candidate_capacity_ah"] == 250
    assert saved["transient"]["voltage_screen_pass"] is True
    assert (tmp_path / "demo" / "transient.csv").exists() and (tmp_path / "demo" / "bus_voltage.svg").exists()
    assert main(["--out", str(tmp_path / "cli")]) == 0


@pytest.mark.parametrize("bad", [
    dict(aging_factor=.5), dict(temperature_factor=.9), dict(design_margin_factor=.99), dict(cell_count=60.5),
    dict(peukert_exponent=.9), dict(max_rate_a_per_ah=0), dict(initial_soc=0), dict(cell_resistance_ohm=math.nan),
    dict(resistance_reference_ah=0), dict(candidate_capacity_ah=(200, 100))])
def test_invalid_configuration_rejected(bad) -> None:
    with pytest.raises(ValueError):
        validate(replace(C, **bad), default_duty())


def test_invalid_duty_rejected() -> None:
    for steps in (default_duty()[1:], (LoadStep(0, 10, "a"), LoadStep(60, -20, "b")),
                  (LoadStep(0, 10, "a"), LoadStep(9 * HOUR, 5, "b")), (LoadStep(0, 10, "a"), LoadStep(.5, 5, "b"))):
        with pytest.raises(ValueError):
            validate(C, steps)
