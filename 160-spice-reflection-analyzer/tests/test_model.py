import numpy as np
import pytest

from reflection.model import Waveform, analyze, find_violations, port_waves, resample_uniform, rolling_gamma


def test_matched_50_ohm_port_has_no_reflected_wave():
    t = np.arange(20) * 1e-12
    v = np.sin(np.arange(20) * .2)
    i = v / 50
    inc, ref = port_waves(Waveform(t, v, i), 50)
    assert np.allclose(inc, v)
    assert np.allclose(ref, 0)


def test_known_100_ohm_load_has_positive_gamma_one_third():
    t = np.arange(10) * 1e-9
    v = np.ones(10)
    i = np.full(10, .01)  # 100 ohm, current directed into the load
    inc, ref = port_waves(Waveform(t, v, i), 50)
    assert np.allclose(ref / inc, 1 / 3)


def test_rolling_complex_gamma_recovers_narrowband_phase_and_magnitude():
    n = np.arange(1000)
    phase = .43
    incident = np.cos(2*np.pi*.07*n)
    reflected = .35*np.cos(2*np.pi*.07*n + phase)
    gamma = rolling_gamma(incident, reflected, 101, .01)
    assert np.abs(gamma[500]) == pytest.approx(.35, abs=.01)
    assert np.angle(gamma[500]) == pytest.approx(phase, abs=.02)


def test_adaptive_time_points_are_resampled_to_uniform_grid():
    t = np.array([0, 1, 2.1, 3, 4.05, 5.0]) * 1e-9
    w = Waveform(t, np.arange(6.0), np.arange(6.0) / 50)
    u = resample_uniform(w)
    assert np.allclose(np.diff(u.time_s), np.median(np.diff(u.time_s)))
    assert u.time_s[0] == 0


def test_nonmonotonic_time_is_rejected():
    w = Waveform(np.array([0., 1., 2., 1., 4.]), np.ones(5), np.zeros(5))
    with pytest.raises(ValueError):
        w.validate()


def test_vswr_threshold_intervals_are_grouped():
    t = np.arange(8, dtype=float)
    vswr = np.array([1., 2., 3., 4., 1.5, np.inf, np.inf, 1.])
    events = find_violations(t, vswr, 2.0)
    assert len(events) == 2
    assert events[0]["start_s"] == 2 and events[0]["end_s"] == 3
    assert events[1]["max_vswr"] == "infinite"


def test_analyzer_masks_low_incident_energy():
    t = np.arange(101) * 1e-12
    v = np.zeros(101)
    i = np.zeros(101)
    v[20:80] = np.sin(np.arange(60) * .2)
    i[20:80] = v[20:80] / 50
    result = analyze(Waveform(t, v, i), window_samples=11, min_incident_rms_v=.1)
    assert np.isnan(result["vswr"][0])
    assert np.isfinite(result["gamma_abs"][50])
