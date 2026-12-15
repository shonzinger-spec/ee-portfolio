import numpy as np
import pytest

from buck_control import (BuckConfig, closed_loop_response, frequency_response,
                          loop_stability, linearize, simulate_reference_step,
                          slope_compensation)


def test_operating_point_duty_accounts_for_inductor_dcr():
    config = BuckConfig()
    load_current = config.output_voltage_v / config.load_resistance_ohm
    required_duty = (config.output_voltage_v + config.inductor_dcr_ohm * load_current) / config.input_voltage_v
    assert config.duty_ratio == pytest.approx(required_duty)


def test_slope_compensation_meets_peak_current_mode_threshold_above_half_duty():
    config = BuckConfig()
    result = slope_compensation(config)
    assert config.duty_ratio > 0.5
    assert result["minimum_compensation_a_per_s"] == pytest.approx(12000.0)
    assert result["selected_compensation_a_per_s"] >= result["minimum_compensation_a_per_s"]
    assert result["modulator_gain_duty_per_v"] > 0.0


def test_slope_compensation_threshold_is_zero_below_half_duty():
    config = BuckConfig(output_voltage_v=12.0, duty_ratio=0.25)
    assert slope_compensation(config)["minimum_compensation_a_per_s"] == 0.0


def test_state_space_includes_inductor_dcr_and_capacitor_esr():
    model = linearize()
    assert model["A"].shape == (2, 2)
    assert model["B_duty"].shape == (2, 1)
    assert model["C"].shape == (1, 2)
    assert model["output_from_inductor_current"] > 0.0
    assert model["output_from_capacitor_voltage"] < 1.0
    assert np.all(np.real(np.linalg.eigvals(model["A"])) < 0.0)


def test_loop_margins_and_closed_loop_response_are_finite():
    stability = loop_stability(points=2500)
    assert stability["gain_crossover_hz"] is not None
    assert stability["phase_margin_deg"] > 45.0
    assert stability["gain_crossover_hz"] < BuckConfig().switching_frequency_hz / 10.0
    response = frequency_response(np.logspace(0, 4, 60))
    assert np.all(np.isfinite(response["closed_loop"]))
    assert np.all(np.isfinite(closed_loop_response(np.array([10.0, 100.0]))))


def test_small_reference_step_settles_without_instability():
    result = simulate_reference_step(step_v=0.01)
    output = result["output_deviation_v"]
    assert np.all(np.isfinite(output))
    assert output[-1] == pytest.approx(0.01, abs=1e-4)
    assert np.max(np.abs(output)) < 0.02


def test_invalid_frequency_grid_is_rejected():
    with pytest.raises(ValueError):
        frequency_response(np.array([0.0]))
