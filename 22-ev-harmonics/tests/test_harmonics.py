import numpy as np
import pytest

from power_quality import (FleetConfig, apply_filter, build_fleet_waveform,
                           distortion_metrics, evaluate_current_limits,
                           harmonic_spectrum, ieee519_limits, size_shunt_filter)


def test_fft_recovers_fundamental_and_harmonic_rms():
    frequency = 60.0
    sample_rate = 60.0 * 1024
    time = np.arange(10 * 1024) / sample_rate
    waveform = np.sqrt(2) * (10 * np.sin(2 * np.pi * frequency * time)
                             + 1.0 * np.sin(5 * 2 * np.pi * frequency * time))
    spectrum = harmonic_spectrum(waveform, frequency, sample_rate)
    metrics = distortion_metrics(spectrum, maximum_demand_current_a=10.0)
    assert spectrum[1] == pytest.approx(10.0, rel=1e-10)
    assert spectrum[5] == pytest.approx(1.0, rel=1e-10)
    assert metrics["thd_percent"] == pytest.approx(10.0)
    assert metrics["tdd_percent"] == pytest.approx(10.0)


def test_ieee519_ratio_selects_tdd_and_current_row():
    lower = ieee519_limits(isc_a=10000, il_a=1000, voltage_kv=0.48)
    middle = ieee519_limits(isc_a=30000, il_a=1000, voltage_kv=0.48)
    assert lower["tdd_limit_percent"] == 5.0
    assert middle["tdd_limit_percent"] == 8.0
    assert middle["order_band_limits_percent_il"][0] == 7.0


def test_fleet_waveform_and_filter_sizing_are_finite_and_reducing():
    config = FleetConfig(charger_count=20, cycles=4)
    time, current, _ = build_fleet_waveform(config)
    sample_rate = config.fundamental_hz * config.samples_per_cycle
    spectrum = harmonic_spectrum(current, config.fundamental_hz, sample_rate)
    design = size_shunt_filter(spectrum, 480, config.fundamental_hz, 20000,
                               maximum_kvar=300)
    filtered = apply_filter(spectrum, design, 480, config.fundamental_hz, 20000)
    before = np.sqrt(sum(spectrum[h] ** 2 for h in range(2, 51)))
    after = np.sqrt(sum(filtered[h] ** 2 for h in range(2, 51)))
    assert np.all(np.isfinite(current))
    assert len(time) == len(current)
    assert design["inductance_h_per_phase"] > 0
    assert design["capacitance_f_per_phase"] > 0
    assert after <= before


def test_limit_assessment_uses_tdd_and_individual_orders():
    spectrum = {order: 0.0 for order in range(1, 51)}
    spectrum[1] = 1000.0
    spectrum[5] = 50.0
    limits = ieee519_limits(isc_a=30000, il_a=1000, voltage_kv=0.48)
    result = evaluate_current_limits(spectrum, 1000, limits)
    assert result["tdd_percent"] == pytest.approx(5.0)
    assert result["tdd_pass"] is True
    assert result["individual"][5]["pass"] is True
    spectrum[5] = 100.0
    assert evaluate_current_limits(spectrum, 1000, limits)["individual"][5]["pass"] is False
