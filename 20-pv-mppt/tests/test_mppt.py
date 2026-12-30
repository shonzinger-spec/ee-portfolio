from functools import lru_cache

import numpy as np
import pytest

from pv_mppt import (PeakScan, PVConfig, array_current, highest_peak_power, incremental_conductance_direction,
                     power_curve, simulate_controller, string_voltage)
from pv_mppt.mppt import perturb_observe_direction
from pv_mppt.pv import substring_voltage


def test_single_diode_curve_is_finite_and_power_has_positive_peak():
    config = PVConfig()
    irradiance = np.array([1000.0, 1000.0, 1000.0])
    voc = string_voltage(0.0, irradiance, config)
    voltage = np.linspace(0.0, voc, 120)
    current, power = power_curve(irradiance, voltage, config)
    assert np.all(np.isfinite(current))
    assert np.all(np.isfinite(power))
    assert power.max() > 0.0
    assert current[0] > current[-1]


def test_partial_shading_reduces_available_power():
    full = np.array([1000.0, 1000.0, 1000.0])
    shaded = np.array([1000.0, 300.0, 1000.0])
    voltage = np.linspace(0.0, string_voltage(0, full), 160)
    _, full_power = power_curve(full, voltage, PVConfig())
    _, shaded_power = power_curve(shaded, voltage, PVConfig())
    assert shaded_power.max() < full_power.max()


def test_incremental_conductance_direction_uses_power_slope():
    assert incremental_conductance_direction(20.0, 4.0, 1.0, -0.1) == 1
    assert incremental_conductance_direction(20.0, 4.0, 1.0, -0.3) == -1
    assert incremental_conductance_direction(20.0, 4.0, 1.0, -0.2) == 0


def test_perturb_observe_reverses_when_power_falls():
    assert perturb_observe_direction(100.0, 90.0, 1) == -1
    assert perturb_observe_direction(100.0, 110.0, 1) == 1


@pytest.mark.parametrize("algorithm", ["po", "inccond", "scan"])
def test_converter_simulation_stays_finite_and_in_duty_bounds(algorithm):
    result = simulate_controller(algorithm, duration_s=2.0, dt_s=0.004)
    for key in ("voltage_pv_v", "current_pv_a", "power_pv_w", "voltage_out_v", "duty"):
        assert np.all(np.isfinite(result[key]))
    assert np.all((result["duty"] >= 0.05) & (result["duty"] <= 0.90))
    assert np.min(result["voltage_out_v"]) >= 0.0


def test_invalid_voltage_rejected():
    with pytest.raises(ValueError):
        array_current(-1.0, [1000.0, 1000.0, 1000.0])


@lru_cache(maxsize=None)
def _peak(irradiance):
    return highest_peak_power(np.array(irradiance))


def highest_peak(irradiance):
    return _peak(tuple(irradiance))


def test_highest_peak_matches_the_voltage_sweep():
    shaded = np.array([720.0, 260.0, 900.0])
    voltage = np.linspace(0.0, string_voltage(0.0, shaded), 150)
    assert power_curve(shaded, voltage)[1].max() == pytest.approx(highest_peak(shaded), rel=2e-3)


@pytest.mark.parametrize("current", [0.0, 1.0, 3.0, 4.5])
@pytest.mark.parametrize("irradiance", [400.0, 1000.0, 1200.0])
def test_substring_voltage_satisfies_the_diode_equation(current, irradiance):
    c = PVConfig()
    photocurrent = 5.0 * irradiance / 1000.0
    voltage = substring_voltage(current, irradiance)
    if current > photocurrent:
        assert voltage == -c.bypass_drop_v
        return
    junction = voltage + current * c.series_resistance_ohm
    i0 = (5.0 - 21.0 / 300.0) / (np.exp(21.0 / 1.2) - 1.0)
    assert photocurrent - i0 * (np.exp(junction / 1.2) - 1.0) - junction / 300.0 == pytest.approx(current, abs=1e-5)


def test_open_circuit_voltage_rises_above_reference_irradiance():
    assert substring_voltage(0.0, 1000.0) == pytest.approx(21.0, abs=1e-6)
    assert substring_voltage(0.0, 1200.0) == pytest.approx(21.0 + 1.2 * np.log(1.2), abs=5e-3)


@pytest.fixture(scope="module")
def runs():
    return {name: simulate_controller(name) for name in ("po", "inccond", "scan")}


def settled(run, end_s):
    window = (run["time_s"] > end_s - 1.0) & (run["time_s"] < end_s)
    return run["power_pv_w"][window].mean()


@pytest.mark.parametrize("algorithm", ["po", "inccond", "scan"])
def test_trackers_reach_the_single_peak_in_even_light(runs, algorithm):
    assert settled(runs[algorithm], 4.0) > 0.99 * highest_peak([1000.0, 1000.0, 1000.0])


@pytest.mark.parametrize("algorithm", ["po", "inccond"])
def test_local_trackers_stay_on_a_lower_peak_under_shade(runs, algorithm):
    assert settled(runs[algorithm], 8.0) < 0.85 * highest_peak([1000.0, 480.0, 1000.0])
    assert settled(runs[algorithm], 12.0) < 0.60 * highest_peak([720.0, 260.0, 900.0])


def test_scan_ends_within_three_percent_of_the_highest_peak(runs):
    for end, irradiance in ((8.0, [1000.0, 480.0, 1000.0]), (12.0, [720.0, 260.0, 900.0]),
                            (16.0, [950.0, 780.0, 500.0])):
        assert settled(runs["scan"], end) > 0.97 * highest_peak(irradiance)
    assert runs["scan"]["power_pv_w"].mean() > 1.05 * runs["po"]["power_pv_w"].mean()


@pytest.mark.parametrize("irradiance", [[1000.0, 1000.0, 300.0], [1000.0, 300.0, 300.0], [600.0, 600.0, 600.0]])
def test_scan_works_for_other_patterns(irradiance):
    run = simulate_controller("scan", duration_s=8.0, dt_s=0.004,
                              profile=lambda t: np.array([1000.0] * 3 if t < 2.0 else irradiance))
    assert settled(run, 8.0) > 0.97 * highest_peak(irradiance)


def test_converter_accounts_for_all_energy(runs):
    run, t = runs["po"], runs["po"]["time_s"]
    v_in, v_out, i, duty = (run[k] for k in ("voltage_pv_v", "voltage_out_v", "inductor_current_a", "duty"))
    supplied = np.trapezoid(run["power_pv_w"], t)
    used = (np.trapezoid(v_out**2 / 15.0, t) + np.trapezoid(0.08 * i**2, t)
            + np.trapezoid(0.04 * (1 - duty) * i * v_out, t))
    stored = 0.5 * np.array([0.020, 0.050, 0.005]) @ np.array(
        [v[-1]**2 - v[0]**2 for v in (v_in, v_out, i)])
    assert used + stored == pytest.approx(supplied, rel=1e-3)


def test_scan_sweeps_stops_early_and_returns_in_steps():
    scan = PeakScan(5.0, 40.0, max_current_a=5.0, step_v=10.0, return_step_v=6.0)
    assert scan.update(30.0, 100.0, 105.0) is None      # a 5 % change is ignored
    assert scan.update(30.0, 80.0, 100.0) == 40.0
    assert scan.update(40.0, 90.0, 80.0) == 30.0
    assert scan.update(30.0, 60.0, 90.0) == 20.0        # 20 V x 5 A could still beat 90 W
    assert scan.update(20.0, 70.0, 60.0) == 26.0        # 10 V x 5 A could not, so return
    assert scan.update(26.0, 60.0, 70.0) == 32.0
    assert scan.update(32.0, 60.0, 60.0) == 38.0
    assert scan.update(38.0, 80.0, 60.0) == 40.0        # the best point
    assert scan.update(40.0, 40.0, 80.0) is None        # settling, so no new sweep
    with pytest.raises(ValueError):
        PeakScan(20.0, 10.0, 5.0)
