import numpy as np
import pytest

from microgrid_ems import DispatchInputs, solve_dispatch
from microgrid_ems.dispatch import DispatchConfig, example_inputs


def test_dispatch_obeys_energy_balance_soc_and_binary_modes():
    inputs = example_inputs()
    result = solve_dispatch(inputs)
    supply = (result["diesel_kw"] + result["grid_kw"] + result["solar_used_kw"]
              + result["discharge_kw"] + result["unserved_kw"])
    demand = inputs.load_kw + result["charge_kw"]
    np.testing.assert_allclose(supply, demand, atol=1e-6)
    expected_soc = result["soc_kwh"][:-1] + 0.95 * result["charge_kw"]
    expected_soc -= result["discharge_kw"] / 0.95
    np.testing.assert_allclose(result["soc_kwh"][1:], expected_soc, atol=1e-6)
    assert np.all(result["soc_kwh"] >= 50.0 - 1e-7)
    assert np.all(result["soc_kwh"] <= 225.0 + 1e-7)
    assert np.all(result["charge_kw"] * result["discharge_kw"] <= 1e-7)
    assert np.all(result["diesel_kw"] <= 500.0 + 1e-7)
    assert np.all(result["diesel_kw"] >= 50.0 * result["diesel_on"] - 1e-7)
    assert np.max(result["unserved_kw"]) < 1e-6


def test_time_of_use_spread_uses_battery_and_returns_to_initial_soc():
    result = solve_dispatch()
    assert np.sum(result["charge_kw"]) > 0.0
    assert np.sum(result["discharge_kw"]) > 0.0
    assert result["soc_kwh"][0] == pytest.approx(result["soc_kwh"][-1])


def test_unserved_load_is_explicit_when_generation_and_grid_are_insufficient():
    inputs = DispatchInputs(np.full(24, 1200.0), np.zeros(24), np.full(24, 0.2))
    result = solve_dispatch(inputs, DispatchConfig(battery_power_kw=0.0))
    assert np.sum(result["unserved_kw"]) > 0.0
    assert np.all(result["unserved_kw"] <= inputs.load_kw)


def test_invalid_profiles_are_rejected():
    with pytest.raises(ValueError):
        DispatchInputs(np.zeros(23), np.zeros(24), np.zeros(24))
    with pytest.raises(ValueError):
        DispatchInputs(np.full(24, -1.0), np.zeros(24), np.zeros(24))


def test_dispatch_uses_diesel_during_expensive_peak_when_cost_effective():
    result = solve_dispatch()
    assert np.sum(result["diesel_kw"]) > 0.0


def reference_cost(inputs, config, step=0.5):
    """Independent dynamic program over a stored-energy grid and the diesel on/off state."""
    low = config.soc_min_fraction * config.battery_energy_kwh
    high = config.soc_max_fraction * config.battery_energy_kwh
    energy = np.arange(low, high + 1e-9, step)
    start = int(round((config.initial_soc_fraction * config.battery_energy_kwh - low) / step))
    change = energy[None, :] - energy[:, None]
    battery = np.where(change > 0, change / config.charge_efficiency, change * config.discharge_efficiency)
    allowed = np.abs(battery) <= config.battery_power_kw + 1e-9
    wear = config.battery_throughput_cost_per_kwh * np.abs(battery)
    future = np.full((2, len(energy)), np.inf)
    future[:, start] = 0.0
    for hour in reversed(range(24)):
        price = inputs.grid_price_per_kwh[hour]
        need = np.maximum(inputs.load_kw[hour] - inputs.solar_available_kw[hour] + battery, 0.0)
        off = np.where(need <= config.grid_import_max_kw, price * need, np.inf)
        least = np.maximum(need - config.grid_import_max_kw, config.diesel_min_kw)
        most = np.clip(need, config.diesel_min_kw, config.diesel_max_kw)
        diesel = most if price > config.diesel_fuel_cost_per_kwh else least
        on = np.where(diesel <= config.diesel_max_kw, config.diesel_fixed_cost_per_hour
                      + config.diesel_fuel_cost_per_kwh * diesel + price * np.maximum(need - diesel, 0.0), np.inf)
        stay_off = (np.where(allowed, off + wear, np.inf) + future[0]).min(axis=1)
        run = (np.where(allowed, on + wear, np.inf) + future[1]).min(axis=1)
        future = np.array([np.minimum(stay_off, run + config.diesel_start_cost), np.minimum(stay_off, run)])
    return future[0, start]


def test_cost_matches_independent_dynamic_program():
    result = solve_dispatch()
    assert result["objective_cost"] == pytest.approx(reference_cost(example_inputs(), DispatchConfig()), abs=1e-6)


@pytest.mark.parametrize("seed", range(4))
def test_cost_is_optimal_for_other_days(seed):
    rng = np.random.default_rng(seed)
    inputs = DispatchInputs(rng.uniform(150, 700, 24), rng.uniform(0, 250, 24), rng.uniform(0.05, 0.6, 24))
    cost, reference = solve_dispatch(inputs)["objective_cost"], reference_cost(inputs, DispatchConfig())
    # The reference is limited to its energy grid, so it can only be equal or slightly worse.
    assert reference - 0.5 <= cost <= reference + 1e-6


def test_cost_is_the_sum_of_its_parts():
    inputs, config, result = example_inputs(), DispatchConfig(), solve_dispatch()
    on = np.round(result["diesel_on"])
    starts = np.sum(np.diff(on, prepend=0) > 0)
    parts = (np.sum(inputs.grid_price_per_kwh * result["grid_kw"])
             + config.diesel_fuel_cost_per_kwh * np.sum(result["diesel_kw"])
             + config.diesel_fixed_cost_per_hour * np.sum(on) + config.diesel_start_cost * starts
             + config.battery_throughput_cost_per_kwh * np.sum(result["charge_kw"] + result["discharge_kw"]))
    assert result["objective_cost"] == pytest.approx(parts, abs=1e-6)


def test_shortfall_equals_missing_capacity():
    inputs = DispatchInputs(np.full(24, 1200.0), np.zeros(24), np.full(24, 0.2))
    result = solve_dispatch(inputs, DispatchConfig(battery_power_kw=0.0))
    np.testing.assert_allclose(result["unserved_kw"], 100.0, atol=1e-6)


@pytest.mark.parametrize("field", ["diesel_fuel_cost_per_kwh", "battery_energy_kwh", "grid_import_max_kw"])
@pytest.mark.parametrize("value", [float("nan"), float("inf")])
def test_non_finite_configuration_is_rejected(field, value):
    with pytest.raises(ValueError, match="finite"):
        DispatchConfig(**{field: value})
