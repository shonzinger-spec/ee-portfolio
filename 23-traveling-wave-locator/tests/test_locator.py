import numpy as np
import pytest

from fault_locator import LineConfig, locate_fault, matched_filter_arrival, simulate_fault


@pytest.mark.parametrize("distance_km", [10.0, 47.35, 100.0, 137.42, 190.0])
def test_two_ended_location_meets_100_meter_tolerance(distance_km):
    config = LineConfig(noise_std_a=0.35)
    record = simulate_fault(distance_km, fault_resistance_ohm=15000.0,
                            config=config, seed=91)
    estimate = locate_fault(record["current_a"], record["current_b"], config)
    assert estimate["distance_inside_line"]
    assert abs(estimate["distance_km"] - distance_km) <= 0.10
    assert estimate["quality_a"] > 0
    assert estimate["quality_b"] > 0


def test_clock_skew_bias_is_removed_by_known_offset_correction():
    config = LineConfig(noise_std_a=0.2)
    record = simulate_fault(80.0, clock_skew_b_s=0.5e-6, config=config, seed=7)
    uncorrected = locate_fault(record["current_a"], record["current_b"], config)
    corrected = locate_fault(record["current_a"], record["current_b"], config,
                             clock_offset_correction_b_s=0.5e-6)
    assert abs(corrected["distance_km"] - 80.0) < abs(uncorrected["distance_km"] - 80.0)
    assert corrected["distance_km"] == pytest.approx(80.0, abs=0.10)


def test_matched_filter_recovers_clean_pulse_center():
    config = LineConfig()
    time = np.arange(5000) / config.sample_rate_hz
    center = 345.67e-6
    pulse = np.exp(-0.5 * ((time - center) / config.pulse_sigma_s) ** 2)
    estimate, _ = matched_filter_arrival(pulse, config.sample_rate_hz, config.pulse_sigma_s)
    assert estimate == pytest.approx(center, abs=0.1e-6)


def test_fault_outside_line_is_rejected():
    with pytest.raises(ValueError):
        simulate_fault(200.0)
