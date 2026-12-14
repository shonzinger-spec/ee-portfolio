"""Relay test: limit-cycle extraction, accuracy, robustness."""

import math

import numpy as np
import pytest

from relay_tuner import RelayTestConfig, analytic_ultimate
from relay_tuner.process import ProcessConfig
from relay_tuner.relay import _local_extrema, run_relay_test

PROC = ProcessConfig()
TEST = RelayTestConfig()


@pytest.fixture(scope="module")
def result():
    return run_relay_test(PROC, TEST)


def test_limit_cycle_converges(result):
    assert result.converged
    assert result.drift_frac <= TEST.amp_tol_frac
    assert result.cycles_used >= TEST.min_cycles


def test_period_accuracy(result):
    eps_ratio = TEST.hysteresis_deg_c / result.amplitude_deg_c
    _ku, pu_th = analytic_ultimate(PROC.gain, PROC.time_constant_s,
                                   PROC.dead_time_s, eps_ratio)
    assert abs(result.pu_s - pu_th) / pu_th <= 0.08


def test_ku_within_describing_function_bias(result):
    eps_ratio = TEST.hysteresis_deg_c / result.amplitude_deg_c
    ku_th, _ = analytic_ultimate(PROC.gain, PROC.time_constant_s,
                                 PROC.dead_time_s, eps_ratio)
    # known DF harmonic bias: peak-to-peak exceeds the fundamental
    assert 0.5 <= result.ku / ku_th <= 1.0


def test_extraction_is_deterministic():
    a = run_relay_test(PROC, TEST)
    b = run_relay_test(PROC, TEST)
    assert a.ku == b.ku and a.pu_s == b.pu_s


def test_local_extrema_finds_peaks_valleys():
    th = np.arange(2000) * 0.1
    y = 50.0 + 2.0 * np.sin(2 * math.pi * th / 40.0)
    peaks, valleys = _local_extrema(y, 50.0)
    assert peaks.size == valleys.size == 5      # 200 s / 40 s = 5 cycles
    assert abs(y[peaks].mean() - 52.0) < 1e-6
    assert abs(y[valleys].mean() - 48.0) < 1e-6


def test_max_time_flags_unconverged():
    cfg = RelayTestConfig(max_time_s=120.0)     # far too short
    res = run_relay_test(PROC, cfg)
    assert not res.converged


def test_noisy_run_with_wide_hysteresis():
    cfg = RelayTestConfig(noise_sigma_deg_c=0.15, noise_seed=9501,
                          hysteresis_deg_c=0.6)
    res = run_relay_test(PROC, cfg)
    assert res.converged
    assert res.ku == pytest.approx(
        run_relay_test(PROC, cfg).ku, rel=1e-12)


def test_invalid_relay_configs_rejected():
    with pytest.raises(ValueError):
        RelayTestConfig(amplitude_percent=0.0)
    with pytest.raises(ValueError):
        RelayTestConfig(hysteresis_deg_c=-1.0)
    with pytest.raises(ValueError):
        RelayTestConfig(min_cycles=2)
    with pytest.raises(ValueError):
        RelayTestConfig(amp_tol_frac=0.0)
    with pytest.raises(ValueError):
        RelayTestConfig(noise_sigma_deg_c=-1.0)
