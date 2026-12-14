"""Compensation map: validation, periodic interpolation, wraparound."""

import math

import numpy as np
import pytest

from servo_cogging import (CompensationMap, PlantConfig, interpolate_map,
                           interpolate_scalar)
from servo_cogging.plant import TWO_PI

PLANT = PlantConfig()
N = 1440


def _known_map():
    f = lambda th: 1.7e-3 * np.sin(3 * th) + 0.9e-3 * np.cos(7 * th)
    centers = (np.arange(N) + 0.5) * TWO_PI / N
    return CompensationMap(n_bins=N, values_nm=f(centers)), f


def test_validate_accepts_good_map():
    m, _ = _known_map()
    m.validate(PLANT)


def test_validate_rejects_bad_maps():
    with pytest.raises(ValueError):
        CompensationMap(n_bins=N, values_nm=np.full(N, np.nan)).validate(PLANT)
    with pytest.raises(ValueError):
        CompensationMap(n_bins=N, values_nm=np.zeros(N - 1)).validate(PLANT)
    with pytest.raises(ValueError):
        CompensationMap(n_bins=180, values_nm=np.zeros(180)).validate(PLANT)  # < 6*m
    with pytest.raises(ValueError):
        CompensationMap(n_bins=700, values_nm=np.zeros(700)).validate(PLANT)  # %60 != 0


def test_exact_at_bin_centres():
    m, _ = _known_map()
    got = interpolate_map(m, m.theta_centers_rad)
    assert float(np.max(np.abs(got - m.values_nm))) <= 1e-12


def test_midpoint_is_linear_average():
    m, _ = _known_map()
    w = m.bin_width_rad
    for j in range(0, N, 97):
        th = (j + 1.0) * w                     # boundary between centres j, j+1
        v = float(interpolate_map(m, np.array([th]))[0])
        expect = 0.5 * (m.values_nm[j] + m.values_nm[(j + 1) % N])
        assert v == pytest.approx(expect, abs=1e-15)


def test_scalar_matches_vector_path():
    m, _ = _known_map()
    rng = np.random.default_rng(3)
    for th in rng.uniform(-1.0, TWO_PI + 1.0, 200):
        assert interpolate_scalar(m, float(th)) == pytest.approx(
            float(interpolate_map(m, np.array([th]))[0]), abs=1e-15)


def test_periodic_wraparound_continuous():
    m, f = _known_map()
    eps = 1e-9
    v_lo = float(interpolate_map(m, np.array([TWO_PI - eps]))[0])
    v_hi = float(interpolate_map(m, np.array([eps]))[0])
    # both sit in the same wrap segment, ~2*eps apart on the circle
    slope = (m.values_nm[0] - m.values_nm[N - 1]) / m.bin_width_rad
    assert abs(v_lo - v_hi) <= abs(slope) * 2 * eps + 1e-12
    # far outside the domain wraps too
    for off in (-2 * TWO_PI, -1.0, TWO_PI, 3 * TWO_PI, 100.0):
        assert float(interpolate_map(m, np.array([off]))[0]) == pytest.approx(
            float(interpolate_map(m, np.array([math.fmod(off, TWO_PI)]))[0]),
            abs=1e-12)


def test_zeros_map_is_a_noop():
    z = CompensationMap.zeros(N)
    th = np.linspace(0.0, TWO_PI, 1000)
    assert np.all(interpolate_map(z, th) == 0.0)
