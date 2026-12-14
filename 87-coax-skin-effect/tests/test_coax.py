"""Unit tests for the coax skin-effect / telegrapher / pulse models."""

import math

import numpy as np
import pytest

from coax import Cable, R_dc_per_m, alpha_db_per_m, conductor_R_per_m, \
    gaussian_pulse, propagate, rise_time_10_90, skin_depth, \
    surface_resistance, z0
from coax.line import C_LIGHT, EPS_0

C = Cable()


def test_skin_depth_sqrt_law():
    assert skin_depth(1e9) == pytest.approx(math.sqrt(2 * C.rho
                                      / (2 * math.pi * 1e9 * C.mu)))
    assert skin_depth(1e6) / skin_depth(1e9) == pytest.approx(math.sqrt(1000))


def test_surface_resistance():
    assert surface_resistance(1e9) == pytest.approx(
        C.rho / skin_depth(1e9))


def test_conductor_R_regimes():
    assert conductor_R_per_m(1e3, C.a_m) == pytest.approx(R_dc_per_m(C.a_m))
    r10, r1g = conductor_R_per_m(1e7, C.a_m), conductor_R_per_m(1e9, C.a_m)
    assert r1g / r10 == pytest.approx(10.0, rel=0.02)


def test_line_constants():
    ln = math.log(C.b_m / C.a_m)
    assert C.L_per_m == pytest.approx(C.mu / (2 * math.pi) * ln)
    assert C.C_per_m == pytest.approx(2 * math.pi * EPS_0 * C.eps_r / ln)
    # LC product = mu*eps -> propagation speed c/sqrt(eps_r)
    v = 1 / math.sqrt(C.L_per_m * C.C_per_m)
    assert v == pytest.approx(C_LIGHT / math.sqrt(C.eps_r), rel=1e-3)


def test_z0_quasi_tem():
    assert abs(z0(C, 1e6)) == pytest.approx(50.0, abs=0.5)


def test_G_linear_in_f():
    assert C.G_per_m(1e9) / C.G_per_m(1e8) == pytest.approx(10.0)


def test_gamma_and_alpha():
    g = C.gamma(1e9)
    z0f = abs(C.z0(1e9))
    approx = C.R_per_m(1e9) / (2 * z0f) + C.G_per_m(1e9) * z0f / 2
    assert g.real == pytest.approx(approx, rel=0.05)
    assert alpha_db_per_m(C, 1e9) == pytest.approx(g.real * 8.685889638)
    assert g.imag > 0          # forward wave phase


def test_H_magnitude_is_attenuation():
    l = 10.0
    assert abs(C.H(1e9, l)) == pytest.approx(
        math.exp(-C.gamma(1e9).real * l))


def test_pulse_rise_time_measurement():
    fs, n = 40e9, 4096
    y, _t = gaussian_pulse(n, fs, n / 2 / fs, 1e-9 / 1.6867)
    assert rise_time_10_90(y, fs) == pytest.approx(1e-9, rel=0.05)


def test_propagate_attenuates_and_delays():
    fs, n = 40e9, 16384
    y, t = gaussian_pulse(n, fs, 100e-9, 1e-9 / 1.6867)
    yo = propagate(y, fs, C, 10.0)
    assert yo.max() < y.max()                       # attenuated
    assert t[np.argmax(yo)] > t[np.argmax(y)]       # delayed
    v = C_LIGHT / math.sqrt(C.eps_r)
    delay = (t[np.argmax(yo)] - t[np.argmax(y)])
    assert delay == pytest.approx(10.0 / v, rel=0.05)


def test_rise_degradation_monotonic_in_length():
    fs, n = 40e9, 16384
    y, _t = gaussian_pulse(n, fs, 100e-9, 1e-9 / 1.6867)
    rises = [rise_time_10_90(propagate(y, fs, C, l), fs)
             for l in (1.0, 10.0, 50.0)]
    assert rises[0] < rises[1] < rises[2]
