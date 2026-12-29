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
    assert result["status"][-1] == "soc_limit"
    assert result["time_s"][-1] == pytest.approx(0.05 * 3 * 3600 / 10, abs=1e-3)
    assert result["soc"][-1] == pytest.approx(0, abs=1e-8) and np.all(result["soc"] >= 0)
    assert np.all(np.isfinite(result["voltage_v"]))


def test_charging_stops_when_full_and_a_full_cell_can_rest():
    time, amps = profile(-10.0, duration_s=1200)
    charged = simulate(time, amps, initial_soc=0.95)
    assert charged["status"][-1] == "soc_limit" and charged["time_s"][-1] < time[-1]
    for soc in (0.0, 1.0):
        rest = simulate(time, 0 * amps, initial_soc=soc)
        assert rest["time_s"][-1] == time[-1]
    recharge = simulate(time[:20], amps[:20], initial_soc=0.0)
    assert recharge["time_s"][-1] == time[19]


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


NO_REACTION = dict(reaction_preexponential_s=1e-30)


def test_ohmic_heating_and_cooling_follow_the_exponential():
    time, amps = profile(5.0, duration_s=600)
    config = CellConfig(r_polarization_ohm=1e-6, c_polarization_f=1e6, **NO_REACTION)
    result = simulate(time, amps, config=config, initial_temp_c=40.0)
    final = 25 + 5.0**2 * 0.035 * 3.0
    expected = final + (40 - final) * np.exp(-time / (55.0 * 3.0))
    assert result["temperature_c"] == pytest.approx(expected, abs=2e-3)


def test_steady_state_includes_polarization_heat_and_voltage():
    time, amps = profile(3.0, duration_s=2400)
    result = simulate(time, amps, config=CellConfig(**NO_REACTION), initial_soc=0.9)
    assert result["temperature_c"][-1] == pytest.approx(25 + 9 * (0.035 + 0.012) * 3.0, abs=1e-4)
    assert result["voltage_v"][-1] == pytest.approx(ocv_v(result["soc"][-1]) - 3 * (0.035 + 0.012), abs=1e-7)
    # One polarization time constant is 0.012 * 2400 = 28.8 s.
    early = simulate(np.array([0, 28.8]), np.array([3.0, 3.0]), initial_soc=0.9)
    assert ocv_v(early["soc"][-1]) - early["voltage_v"][-1] == pytest.approx(
        3 * 0.035 + 3 * 0.012 * (1 - np.exp(-1)), abs=1e-6)


def test_reaction_rate_and_heat_balance():
    config = CellConfig(thermal_resistance_k_w=1e12, reaction_preexponential_s=1e4,
                        reaction_activation_j_mol=60000.0)
    time, amps = profile(0.0, duration_s=100, step_s=1)
    result = simulate(time, amps, config=config, initial_temp_c=100.0)
    rate = 1e4 * np.exp(-60000.0 / (8.314462618 * 373.15))
    assert result["reaction_fraction"][1] == pytest.approx(rate, rel=0.02)
    # With no cooling, all reaction heat warms the cell.
    assert 55.0 * (result["temperature_c"] - 100) == pytest.approx(180000 * result["reaction_fraction"], rel=1e-4)


def test_hot_cell_keeps_warming_without_current():
    config = CellConfig(reaction_preexponential_s=100.0, reaction_activation_j_mol=30000.0)
    time, amps = profile(0.0, duration_s=60, step_s=1)
    result = simulate(time, amps, config=config, initial_temp_c=100.0)
    assert result["status"][-1] == "thermal_limit"


def test_unsafe_starting_points_are_rejected():
    time, amps = profile(1.0)
    with pytest.raises(ValueError):
        simulate(time, amps, initial_temp_c=260.0)
    with pytest.raises(ValueError):
        CellConfig(resistance_ohm=float("nan"))
