from dataclasses import replace

import numpy as np
import pytest

from fault_locator import LineConfig, locate_fault, matched_filter_arrival, simulate_fault

CFG = LineConfig()
QUIET = LineConfig(noise_std_a=0.0)


def locate(record, config=CFG, **kw):
    return locate_fault(record["current_a"], record["current_b"], config, **kw)


def test_line_constants_by_hand():
    # 2 mH/km and 12.5 nF/km: 1/sqrt(2e-6 * 12.5e-12) = 2e8 m/s; sqrt(2e-6/12.5e-12) = 400 ohm.
    assert CFG.wave_velocity_m_s == pytest.approx(2e8)
    assert CFG.characteristic_impedance_ohm == pytest.approx(400)
    assert CFG.attenuation_neper_per_km == pytest.approx(0.03 / 800)
    assert LineConfig(conductance_s_per_km=1e-7).attenuation_neper_per_km == pytest.approx(0.03 / 800 + 2e-5)


@pytest.mark.parametrize("resistance, amps", [(1.0, 25000 / 201 / 2), (12000.0, 25000 / 12200 / 2)])
def test_fault_current_is_limited_by_the_line(resistance, amps):
    r = simulate_fault(60.0, resistance, config=QUIET)
    assert r["launched_current_a"] == pytest.approx(amps)
    # The bus reflects -0.5 of the voltage, so the terminal sees 1.5 x the current and 0.5 x the voltage.
    k = int(round(r["arrival_a_s"] * 5e6))
    arriving = amps * np.exp(-60 * 0.03 / 800)
    assert r["current_a"][k] == pytest.approx(1.5 * arriving, rel=1e-3)
    assert r["voltage_a_v"][k] == pytest.approx(0.5 * 400 * arriving, rel=1e-3)


def test_echoes_arrive_where_the_path_lengths_say():
    r = simulate_fault(60.0, 500.0, config=QUIET)
    first = r["current_a"][int(round(60 / 0.2 * 5))]
    sigma = lambda path: np.sqrt(1 + path / 200) / np.sqrt(1 + 60 / 200)
    decay = lambda path: np.exp(-(path - 60) * 0.03 / 800)
    # From the fault: 3 x 60 km, -0.5 x -400/1400. Through the fault from B: 140 + 200 km... beyond the record.
    echo = r["current_a"][int(round(180 / 0.2 * 5))]
    assert echo / first == pytest.approx(0.5 * 400 / 1400 * decay(180), rel=0.01)
    # At B: A's reflection passes the fault, 60 + 200 km.
    first_b = r["current_b"][int(round(140 / 0.2 * 5))]
    echo_b = r["current_b"][int(round(260 / 0.2 * 5))]
    assert echo_b / first_b == pytest.approx(-0.5 * 1000 / 1400 * np.exp(-120 * 0.03 / 800), rel=0.01)
    assert sigma(180) > 1


@pytest.mark.parametrize("distance_km", [10.0, 47.35, 100.0, 137.42, 190.0])
def test_location_error_over_many_records(distance_km):
    errors = []
    for seed in range(40):
        e = locate(simulate_fault(distance_km, 12000.0, seed=seed))
        assert e["located"], e["reason"]
        errors.append(1000 * abs(e["distance_km"] - distance_km))
    assert np.median(errors) < 30
    assert max(errors) < 100


def test_noise_alone_is_not_a_fault():
    for seed in range(60):
        rng = np.random.default_rng(seed)
        e = locate_fault(rng.normal(0, 0.35, 6750), rng.normal(0, 0.35, 6750), CFG)
        assert not e["located"] and e["distance_km"] is None
        assert e["reason"] == "no pulse above the noise at terminal A and B"
    assert not locate_fault(np.zeros(6750), np.zeros(6750), CFG)["located"]


def test_too_weak_a_fault_is_reported_as_not_located():
    for seed in range(20):
        assert not locate(simulate_fault(137.42, 100_000.0, seed=seed))["located"]


def test_first_pulse_wins_over_a_larger_later_one():
    r = simulate_fault(60.0, 12000.0, seed=1)
    t = r["time_s"]
    for factor in (1.5, -4.0):
        later = r["current_b"] + factor * 1.5 * np.exp(-0.5 * ((t - 1.2e-3) / 2e-6) ** 2)
        e = locate_fault(r["current_a"], later, CFG)
        assert e["distance_km"] == pytest.approx(60.0, abs=0.1)


def test_impossible_timing_is_rejected():
    r = simulate_fault(190.0, 3000.0, seed=2)
    e = locate(r, clock_offset_correction_b_s=0.3e-3)
    assert not e["located"] and "do not fit" in e["reason"]


def test_clock_skew_moves_the_answer_by_the_known_amount():
    r = simulate_fault(80.0, 3000.0, clock_skew_b_s=0.5e-6, seed=7)
    # 0.5 us at 2e8 m/s, halved: 50 m.
    assert locate(r)["distance_km"] == pytest.approx(79.95, abs=0.02)
    assert locate(r, clock_offset_correction_b_s=0.5e-6)["distance_km"] == pytest.approx(80.0, abs=0.02)


def test_wave_speed_error_is_reported():
    r = simulate_fault(10.0, 1000.0, seed=1)
    e = locate(r)
    assert e["error_per_percent_speed_m"] == pytest.approx(900, abs=1)
    assert locate(simulate_fault(100.0, 1000.0, seed=1))["error_per_percent_speed_m"] < 1
    faster = locate(r, replace(CFG, inductance_h_per_km=2e-3 / 1.01**2))
    assert abs(faster["distance_km"] - e["distance_km"]) * 1000 == pytest.approx(900, abs=5)


def test_matched_filter_timing():
    t = np.arange(5000) / 5e6
    for center in (345.60e-6, 345.67e-6, 345.75e-6):
        for size in (1.0, -3.0):
            pulse = 7.0 + size * np.exp(-0.5 * ((t - center) / 1.5e-6) ** 2)
            estimate, ratio = matched_filter_arrival(pulse, 5e6, 1.5e-6)
            assert estimate == pytest.approx(center, abs=5e-9)
            assert ratio > 100
    noise = np.random.default_rng(3).normal(0, 1, 5000)
    pulse = noise + 5 * np.exp(-0.5 * ((t - 5e-4) / 1.5e-6) ** 2)
    # Peak over noise after matching: 5 * sqrt(sum of template squared) = 5 * sqrt(sqrt(pi) * 7.5).
    assert matched_filter_arrival(pulse, 5e6, 1.5e-6)[1] == pytest.approx(5 * np.sqrt(np.sqrt(np.pi) * 7.5), rel=0.15)


def test_bad_requests_are_refused():
    for args in ((200.0,), (0.0,), (50.0, 0.0), (50.0, np.nan), (50.0, 1000.0, np.nan)):
        with pytest.raises(ValueError):
            simulate_fault(*args)
    with pytest.raises(ValueError, match="too short"):
        simulate_fault(290.0, config=LineConfig(length_km=300.0))
    for changes in (dict(noise_std_a=np.nan), dict(length_km=np.inf), dict(resistance_ohm_per_km=-1.0),
                    dict(terminal_reflection=1.0), dict(sample_rate_hz=1e5), dict(noise_std_a=-1.0)):
        with pytest.raises(ValueError):
            LineConfig(**changes)
    with pytest.raises(ValueError):
        matched_filter_arrival(np.full(100, np.nan), 5e6, 1e-6)
    with pytest.raises(ValueError):
        locate_fault(np.zeros(100), np.zeros(100), CFG, clock_offset_correction_b_s=np.nan)
