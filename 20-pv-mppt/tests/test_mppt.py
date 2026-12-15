import numpy as np
import pytest

from pv_mppt import (PVConfig, array_current, incremental_conductance_direction,
                     power_curve, simulate_controller, string_voltage)
from pv_mppt.mppt import perturb_observe_direction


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


@pytest.mark.parametrize("algorithm", ["po", "inccond"])
def test_converter_simulation_stays_finite_and_in_duty_bounds(algorithm):
    result = simulate_controller(algorithm, duration_s=2.0, dt_s=0.004)
    for key in ("voltage_pv_v", "current_pv_a", "power_pv_w", "voltage_out_v", "duty"):
        assert np.all(np.isfinite(result[key]))
    assert np.all((result["duty"] >= 0.05) & (result["duty"] <= 0.90))
    assert np.min(result["voltage_out_v"]) >= 0.0


def test_invalid_voltage_rejected():
    with pytest.raises(ValueError):
        array_current(-1.0, [1000.0, 1000.0, 1000.0])
