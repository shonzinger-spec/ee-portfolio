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
