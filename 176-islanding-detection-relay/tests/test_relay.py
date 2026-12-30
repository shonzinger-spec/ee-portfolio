from dataclasses import replace
import json
from pathlib import Path

import numpy as np
import pytest

from relay.model import Config, detect_islanding, simulate_case

C = Config()


def ramp(rate, size, start=5.0):
    return lambda t: np.clip(rate * (t - start), 0, size)


def swing(hz, amplitude=.03):
    return lambda t: amplitude * np.sin(2 * np.pi * hz * t + .4)


@pytest.mark.parametrize("phase", np.arange(0, .5, .05))
@pytest.mark.parametrize("noise", [.005, .02])
def test_matched_load_island_is_detected_within_two_seconds(phase, noise):
    separation = 2.0 + phase
    s = simulate_case(True, 5, C, seed=int(phase * 100), separation_s=separation, frequency_noise_hz=noise)
    r = detect_islanding(s, C)
    assert np.max(np.abs(s["frequency_hz"] - 60)) < C.passive_frequency_limit_hz, "passive limits cannot see it"
    assert np.all((s["voltage_pu"] > C.passive_voltage_min_pu) & (s["voltage_pu"] < C.passive_voltage_max_pu))
    assert r["trip"][-1] and r["trip_cause"][-1] == 2
    assert 0 < r["trip_time_s"] - separation <= 1.5
    assert not r["trip"][~s["true_island"]].any()
    active = (r["response_ratio"] > C.response_ratio_trip) & (r["response_coherence"] >= C.response_coherence_trip)
    run = np.convolve(active, np.ones(20), "full")[:len(active)]
    assert np.flatnonzero(r["trip"])[0] == np.flatnonzero(run > 19.5)[0], "trips after 0.2 s in a row"


def test_quiet_grid_does_not_trip():
    for seed in range(10):
        assert not detect_islanding(simulate_case(False, 30, C, seed=seed), C)["trip"][-1]


@pytest.mark.parametrize("disturbance", [
    ramp(.05, .1), ramp(.1, .1), ramp(.2, .3), ramp(.5, .4), ramp(1, .4), ramp(1e9, .1), ramp(1e9, .3),
    ramp(-1e9, .3), swing(.3), swing(.5), swing(.7), swing(1.0), swing(1.3), swing(1.5), swing(2.5), swing(3.0),
    lambda t: 0 * t + .3])
def test_grid_disturbances_do_not_trip(disturbance):
    for seed in range(3):
        r = detect_islanding(simulate_case(False, 10, C, seed=seed, grid_disturbance_hz=disturbance), C)
        assert not r["trip"][-1], r["trip_time_s"]


def test_island_is_found_even_while_frequency_drifts():
    s = simulate_case(True, 5, C, seed=3, separation_s=2.0, grid_disturbance_hz=ramp(.1, .3, 2.0))
    r = detect_islanding(s, C)
    assert r["trip_cause"][-1] == 2 and r["trip_time_s"] <= 4.0


def test_response_ratio_measures_the_response():
    """With the plant lag removed, an island follows 1.35 fd + 1.8 qd exactly."""
    fast = replace(C, plant_time_constant_s=1e-9)
    r = detect_islanding(simulate_case(True, 3, fast, frequency_noise_hz=0), fast)
    expected = np.hypot(1.35 * .04, 1.8 * .02) / .04
    assert r["response_ratio"][-1] == pytest.approx(expected, rel=1e-3)
    assert r["response_coherence"][-1] == pytest.approx(1)


def test_weak_response_does_not_trip():
    """The documented blind zone: an island that responds less than the threshold is not found."""
    results = {scale: detect_islanding(simulate_case(True, 6, C, seed=4, response_scale=scale), C)["trip"][-1]
               for scale in (.3, .6)}
    assert results == {.3: False, .6: True}


@pytest.mark.parametrize("f,q", [(1e-5, 1e-5), (.003, .02), (.04, .003), (.005, .0025)])
def test_too_little_dither_is_reported_as_unavailable(f, q):
    c = replace(C, frequency_shift_amplitude_hz=f, reactive_dither_pu=q)
    for seed in range(3):
        r = detect_islanding(simulate_case(False, 10, c, seed=seed), c)
        assert not r["trip"][-1] and not r["active_detection_available"].any()


def constant(n=200, frequency=60.0, voltage=1.0):
    t = np.arange(n) * C.sample_period_s
    return {"time_s": t, "frequency_hz": np.full(n, frequency), "voltage_pu": np.full(n, voltage),
            "frequency_dither_hz": np.zeros(n), "reactive_dither_pu": np.zeros(n)}


@pytest.mark.parametrize("key,bad", [("frequency_hz", 60.51), ("frequency_hz", 59.49), ("voltage_pu", .879), ("voltage_pu", 1.101)])
def test_passive_limits_persist_then_latch(key, bad):
    s = constant()
    s[key][50:59] = bad
    assert not detect_islanding(s, C)["trip"].any(), "nine samples are not enough"
    s[key][100:110] = bad
    r = detect_islanding(s, C)
    assert np.flatnonzero(r["trip"])[0] == 109 and r["trip"][109:].all()
    assert set(r["trip_cause"][109:]) == {1}


def test_values_at_the_passive_limits_do_not_trip():
    for frequency, voltage in ((60.5, .88), (59.5, 1.10)):
        assert not detect_islanding(constant(frequency=frequency, voltage=voltage), C)["trip"].any()


@pytest.mark.parametrize("key", ["frequency_hz", "voltage_pu"])
def test_missing_readings(key):
    s = simulate_case(False, 4, C, seed=2)
    s[key][100:109] = np.nan
    assert not detect_islanding(s, C)["trip"].any()
    s[key][200:210] = np.nan
    r = detect_islanding(s, C)
    assert np.flatnonzero(r["trip"])[0] == 209 and r["trip_cause"][-1] == 3


def test_single_missing_readings_do_not_stop_detection():
    s = simulate_case(True, 5, C, seed=4, separation_s=2.0)
    s["frequency_hz"][::17] = np.nan
    r = detect_islanding(s, C)
    assert r["trip_cause"][-1] == 2 and 2.0 < r["trip_time_s"] <= 3.5


def test_missing_reading_does_not_clear_a_passive_pickup():
    s = constant()
    s["frequency_hz"][50:61] = 61.0
    s["frequency_hz"][55] = np.nan
    assert np.flatnonzero(detect_islanding(s, C)["trip"])[0] == 60


def test_invalid_signals_and_settings_rejected():
    for bad in (dict(sample_period_s=0), dict(response_window_s=.9), dict(response_coherence_trip=1.0),
                dict(passive_voltage_min_pu=1.2), dict(dither_frequency_hz=50.0), dict(response_ratio_trip=float("nan"))):
        with pytest.raises(ValueError):
            replace(C, **bad).validate()
    short = constant(); short["frequency_hz"] = short["frequency_hz"][:-1]
    lost_dither = constant(); lost_dither["frequency_dither_hz"][3] = np.nan
    for signals in (short, lost_dither):
        with pytest.raises(ValueError):
            detect_islanding(signals, C)
    with pytest.raises(ValueError):
        simulate_case(True, 2, C, separation_s=2.0)


def test_example_matches_the_defaults():
    data = json.loads((Path(__file__).resolve().parents[1] / "examples/demo.json").read_text())
    for key in ("duration_s", "seed", "separation_s"):
        data.pop(key)
    assert Config(**data) == C
