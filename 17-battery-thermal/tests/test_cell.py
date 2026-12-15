import numpy as np
import pytest

from battery_model import CellConfig, ocv_v, simulate


def profile(current, duration_s=600, step_s=10):
    time = np.arange(0, duration_s + step_s, step_s, dtype=float)
    amps = np.full(time.shape, current, dtype=float)
    return time, amps


def test_discharge_coulomb_counting_and_voltage_direction():
    time, amps = profile(1.5)
    result = simulate(time, amps, initial_soc=0.8)
    expected = 0.8 - 1.5 * 600 / (3.0 * 3600)
    assert result["soc"][-1] == pytest.approx(expected, abs=2e-7)
    assert result["voltage_v"][0] < ocv_v(0.8)
    assert result["temperature_c"][-1] > result["temperature_c"][0]
    assert set(result["status"]) == {"normal"}


def test_charge_increases_soc_and_negative_current_voltage_rise():
    time, amps = profile(-1.0)
    result = simulate(time, amps, initial_soc=0.5)
    assert result["soc"][-1] > result["soc"][0]
    assert result["voltage_v"][0] > ocv_v(0.5)


def test_thermal_abuse_trips_limit_and_reaction_fraction_is_bounded():
    time, amps = profile(30.0, duration_s=180, step_s=1)
    config = CellConfig(max_temp_c=40.0, reaction_preexponential_s=1e5,
                        reaction_activation_j_mol=30000, reaction_heat_j=500000)
    result = simulate(time, amps, config=config, initial_soc=0.8, initial_temp_c=39.0)
    assert np.max(result["temperature_c"]) == pytest.approx(40.0, abs=1e-6)
    assert result["time_s"][-1] < time[-1]
    assert "thermal_limit" in result["status"]
    assert np.all((result["reaction_fraction"] >= 0) & (result["reaction_fraction"] <= 1))


def test_soc_limit_is_reported_and_voltage_ocv_is_bounded():
    time, amps = profile(10.0, duration_s=1200, step_s=10)
    result = simulate(time, amps, initial_soc=0.05)
    assert "soc_limit" in result["status"]
    assert np.all(np.isfinite(result["voltage_v"]))


@pytest.mark.parametrize("time,current", [
    ([0, 1, 1], [0, 1, 1]), ([0, 1], [0]), ([0, np.nan], [0, 0]),
])
def test_invalid_profiles_rejected(time, current):
    with pytest.raises(ValueError):
        simulate(time, current)


def test_nonphysical_configuration_rejected():
    with pytest.raises(ValueError):
        CellConfig(capacity_ah=0)


def test_simulation_is_deterministic():
    time, amps = profile(2.0, duration_s=120, step_s=5)
    first = simulate(time, amps)
    second = simulate(time, amps)
    for key in first:
        np.testing.assert_array_equal(first[key], second[key])
