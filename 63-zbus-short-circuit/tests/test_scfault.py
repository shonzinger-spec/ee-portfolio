"""Unit tests for the Zbus short-circuit model."""

import math

import numpy as np
import pytest

from scfault import (C_MAX, UN, build_sequence_zbus, cable_impedance,
                    evaluate_breakers, peak_asym, rx_ratio, slg,
                    source_impedance, three_phase, xfmr_impedance)


@pytest.fixture(scope="module")
def nets():
    return build_sequence_zbus()


def test_zbus_structure(nets):
    _n, z1 = nets[1]
    _n, z2 = nets[2]
    assert np.allclose(z1, z1.T)
    assert np.allclose(z2, z2.T)
    assert np.all(np.real(np.diag(z1)) > 0)
    assert np.all(np.imag(np.diag(z1)) > 0)
    assert abs(z1[1, 1]) > abs(z1[0, 0])


def test_three_phase_matches_series(nets):
    _n, z1 = nets[1]
    z_hand = source_impedance(1) + xfmr_impedance(1)
    assert three_phase(z1, 0) == pytest.approx(
        C_MAX * UN / (math.sqrt(3) * abs(z_hand)), rel=1e-12)
    z_hand_pdu = z_hand + cable_impedance(1)
    assert three_phase(z1, 1) == pytest.approx(
        C_MAX * UN / (math.sqrt(3) * abs(z_hand_pdu)), rel=1e-12)


def test_slg_formula(nets):
    _n, z1 = nets[1]
    _n, z2 = nets[2]
    _n, z0 = nets[0]
    z_hand = 2 * (source_impedance(1) + xfmr_impedance(1)) \
        + source_impedance(0) + xfmr_impedance(0)
    assert slg(z1, z2, z0, 0) == pytest.approx(
        math.sqrt(3) * C_MAX * UN / abs(z_hand), rel=1e-12)
    assert slg(z1, z2, z0, 0) < three_phase(z1, 0)


def test_peak_asym(nets):
    _n, z1 = nets[1]
    rx = rx_ratio(z1, 0)
    ik = three_phase(z1, 0)
    ip, kappa = peak_asym(ik, rx)
    assert kappa == pytest.approx(1.02 + 0.98 * math.exp(-3 * rx))
    assert ip == pytest.approx(kappa * math.sqrt(2) * ik)
    assert 1.0 < kappa < 2.0


def test_breaker_evaluation():
    faults = {"a": 41e3, "b": 16e3}
    assert evaluate_breakers(faults, {"a": 65e3, "b": 18e3}) == []
    v = evaluate_breakers(faults, {"a": 65e3, "b": 10e3})
    assert len(v) == 1 and "b" in v[0]
