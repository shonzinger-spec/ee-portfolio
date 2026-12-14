"""Profiles and metrics: analytic trapezoid, ripple stats, harmonic spectra."""

import math

import numpy as np
import pytest

from servo_cogging import (ac_rms, angle_harmonics, fold_and_bin,
                           reduction_factor, steady_sweep, trapezoid_velocity)
from servo_cogging.plant import TWO_PI


def test_steady_sweep_shape_and_value():
    ref = steady_sweep(2.5, 0.5, 1e-4)
    assert ref.shape == (5000,) and np.all(ref == 2.5)


def test_trapezoid_velocity_position_is_exact_integral():
    ts = 1e-4
    t = np.arange(int(1.0 / ts)) * ts
    v_max, a = 20.0, 300.0
    v, x = trapezoid_velocity(t, v_max, a)
    # numeric integral of the analytic velocity matches the analytic position
    x_num = np.concatenate([[0.0], np.cumsum(0.5 * (v[1:] + v[:-1]) * ts)])
    # trapezoid cumsum carries O(ts^2) error at the accel->cruise kink
    assert float(np.max(np.abs(x - x_num))) < 2e-6
    # endpoints and continuity
    assert v[0] == 0.0 and abs(v[-1]) < 1e-12   # decel lands at rest
    t_acc = v_max / a
    # first sample after the ramp sits on the cruise plateau
    assert v[int(t_acc / ts) + 1] == pytest.approx(v_max, abs=1e-9)
    assert float(np.max(v)) <= v_max + 1e-12


def test_trapezoid_distance_matches_area():
    ts = 1e-4
    t = np.arange(int(1.0 / ts)) * ts
    v, x = trapezoid_velocity(t, 20.0, 300.0)
    # distance = v_max * T - v_max^2 / a with T the LAST sample time
    expect = 20.0 * t[-1] - 20.0 ** 2 / 300.0
    assert x[-1] == pytest.approx(expect, rel=1e-9)


def test_ac_rms_of_offset_sine():
    x = 5.0 + 2.0 * np.sin(np.linspace(0, 4 * math.pi, 10001, endpoint=False))
    assert ac_rms(x) == pytest.approx(2.0 / math.sqrt(2), rel=1e-9)


def test_fold_and_bin_uniform_grid_exact():
    n = 720
    theta = np.arange(n) * TWO_PI / n
    y = np.sin(2 * theta)
    centers, means, counts = fold_and_bin(theta, y, n)
    assert np.all(counts == 1)
    assert np.all(np.isfinite(means))


def test_angle_harmonics_recovers_known_amplitudes():
    n = 8192
    theta = np.arange(n) * TWO_PI / n
    y = 0.7e-3 * np.sin(60 * theta + 0.3) + 0.25e-3 * np.sin(180 * theta)
    spec = angle_harmonics(theta, y, 360, n_bins=n)
    assert spec[59] == pytest.approx(0.7e-3, abs=1e-9)
    assert spec[179] == pytest.approx(0.25e-3, abs=1e-9)
    assert spec[29] < 1e-12


def test_reduction_factor_and_guards():
    assert reduction_factor(4.0, 0.5) == 8.0
    with pytest.raises(ValueError):
        reduction_factor(0.0, 1.0)
    with pytest.raises(ValueError):
        reduction_factor(1.0, -1.0)
