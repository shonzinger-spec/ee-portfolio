"""Unit tests for the waveform synth, DFT measurement and limit checks."""

import math

import numpy as np
import pytest

from power704 import (LIMITS, clean_wave, dc_component,
                      estimate_frequency, evaluate, harmonic_amplitudes,
                      noisy_wave, thd, vrms)

FS, N = 200e3, 32768


def test_clean_wave_rms_and_freq():
    x = clean_wave(417.0, FS, N)
    assert vrms(x) == pytest.approx(115.0, rel=1e-3)
    assert estimate_frequency(x, FS) == pytest.approx(417.0, abs=0.1)
    assert abs(dc_component(x)) < 0.1


def test_noisy_wave_freq_robust():
    x = noisy_wave(417.0, FS, N, harmonics={3: 2.0, 5: 1.5})
    assert estimate_frequency(x, FS) == pytest.approx(417.0, abs=0.1)


def test_harmonics_recovered():
    x = noisy_wave(400.0, FS, N, harmonics={3: 2.0, 5: 1.5},
                   with_noise=False)
    h = harmonic_amplitudes(x, FS, 400.0)
    assert h[2] == pytest.approx(115.0 * 0.02, rel=0.03)
    assert h[4] == pytest.approx(115.0 * 0.015, rel=0.03)
    assert thd(x, FS, 400.0) == pytest.approx(
        math.sqrt(0.02 ** 2 + 0.015 ** 2), abs=0.003)


def test_evaluate_in_spec():
    r = evaluate(115.0, 400.0, 0.02, 0.01, [115.0, 0, 2.3, 0, 1.7])
    assert r.ok


def test_evaluate_violations():
    r = evaluate(120.0, 850.0, 0.06, 0.5, [120.0, 0, 0, 0, 7.2])
    cats = " ".join(r.violations)
    assert "voltage" in cats and "frequency" in cats
    assert "THD" in cats and "DC" in cats and "harmonic 5" in cats


def test_single_harmonic_limit():
    r = evaluate(115.0, 400.0, 0.04, 0.0, [115.0, 0, 4.6])
    assert not r.ok and any("harmonic 3" in v for v in r.violations)
    assert 0.04 < LIMITS["thd_max"]      # THD alone would pass
