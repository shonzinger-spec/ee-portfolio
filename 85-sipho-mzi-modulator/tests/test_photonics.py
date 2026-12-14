"""Unit tests for the plasma-dispersion and MZI models."""

import math

import numpy as np
import pytest

from photonics import MZI, chirp_factor, delta_alpha_cm, delta_n, \
    henry_factor, modulation_depth
from photonics.plasma import K0

M = MZI()


def test_delta_n_formula_and_sign():
    assert delta_n(1e18) == pytest.approx(-(8.8e-22 * 1e18
                                             + 8.5e-18 * 1e18 ** 0.8))
    assert delta_n(1e18) < 0
    assert delta_n(0.0) == 0.0
    # odd extension for depletion stays real and opposite
    assert delta_n(-1e18) == pytest.approx(-delta_n(1e18))


def test_delta_alpha_formula():
    assert delta_alpha_cm(1e18) == pytest.approx(8.5e-18 * 1e18
                                                 + 6.2e-18 * 1e18 ** 0.8)
    assert delta_alpha_cm(-1e18) == pytest.approx(-delta_alpha_cm(1e18))


def test_henry_factor_positive_and_growing():
    h1, h2 = henry_factor(1e17), henry_factor(1e18)
    assert 0 < h1 < h2


def test_phase_shift_and_loss():
    assert M.phase_shift(1.0) == pytest.approx(
        K0 * delta_n(1e17) * M.L_m)
    assert M.phase_shift(1.0) < 0
    assert M.loss_db(1.0) == pytest.approx(
        4.343 * delta_alpha_cm(1e17) * 0.1)
    assert M.loss_db(1.0) > 0
    assert M.phase_shift(0.0) == 0.0 and M.loss_db(0.0) == 0.0


def test_quadrature_bias():
    assert M.power(0.0) == pytest.approx(0.5)


def test_transfer_extremes():
    # drive to the null: phase = pi -> P ~ 0
    v_null = (math.pi - M.bias_phase) / M.phase_shift(1.0)
    assert M.power(v_null) < 1e-3
    # drive to the peak: phase = 0 -> P ~ 1 (minus small loss)
    v_peak = -M.bias_phase / M.phase_shift(1.0)
    assert M.power(v_peak) > 0.9


def test_modulation_depth():
    p = np.array([0.0, 0.5, 1.0, 0.5])
    assert modulation_depth(p) == pytest.approx(1.0)
    assert modulation_depth(np.ones(10)) == 0.0


def test_carrier_filter_lowpass():
    f = np.array([0.0, 1e7, 1e9])
    h = M.carrier_filter(f)
    assert abs(h[0]) == pytest.approx(1.0)
    expect = 1 / math.sqrt(1 + (2 * math.pi * 1e9 * M.tau_s) ** 2)
    assert abs(h[2]) == pytest.approx(expect)


def test_rf_response_rolls_off():
    md_lo, _ = M.rf_response(1e7, 0.5, 0.1)
    md_hi, _ = M.rf_response(1e9, 0.5, 0.1)
    assert md_lo > md_hi
    analytic = math.sqrt(1 + (2 * math.pi * 1e7 * M.tau_s) ** 2) / \
        math.sqrt(1 + (2 * math.pi * 1e9 * M.tau_s) ** 2)
    assert md_hi / md_lo == pytest.approx(analytic, rel=0.15)


def test_chirp_pure_phase_is_minus_one():
    fs, n = 2e11, 4096
    t = np.arange(n) / fs
    phi = math.pi / 2 + 0.1 * np.sin(2 * math.pi * 5e9 * t)
    p = np.abs(0.5 * (np.exp(1j * phi) + 1.0)) ** 2
    assert chirp_factor(phi, p, 1 / fs) == pytest.approx(-1.0, abs=0.05)
