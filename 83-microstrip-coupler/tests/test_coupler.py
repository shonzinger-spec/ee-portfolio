"""Unit tests for the microstrip line and coupler S-parameter models."""

import math

import pytest

from coupler import Coupler, eps_eff, eps_eff_f, s_params, z0_microstrip

C = Coupler(z0=50.0, coupling=0.3162)


def test_z0_hammerstad_monotonic():
    z1 = z0_microstrip(0.6e-3, 0.635e-3, 4.4)
    z2 = z0_microstrip(1.2e-3, 0.635e-3, 4.4)
    z3 = z0_microstrip(0.3e-3, 0.635e-3, 4.4)
    assert z3 > z1 > z2


def test_eps_eff_bounds():
    ee = eps_eff(0.6e-3, 0.635e-3, 4.4)
    assert 1 < ee < 4.4
    assert eps_eff_f(1e6, 0.6e-3, 0.635e-3, 4.4) == pytest.approx(ee,
                                                                 rel=1e-6)
    assert eps_eff_f(1e11, 0.6e-3, 0.635e-3, 4.4) > ee


def test_even_odd_impedances():
    assert C.z0e * C.z0o == pytest.approx(C.z0 ** 2)
    assert (C.z0e - C.z0o) / (C.z0e + C.z0o) == pytest.approx(C.coupling)


def test_quarter_wave_at_design():
    assert C.theta(5e9) == pytest.approx(math.pi / 2)


def test_center_frequency_sparams():
    s = s_params(C, 5e9)
    assert abs(s["S11"]) < 1e-9
    assert abs(s["S31"]) < 1e-9
    assert abs(s["S41"]) == pytest.approx(C.coupling, abs=1e-9)
    assert abs(s["S21"]) == pytest.approx(math.sqrt(1 - C.coupling ** 2),
                                          abs=1e-9)


def test_power_conservation_sweep():
    for f in [1e9, 2.3e9, 5e9, 7.7e9, 10e9]:
        s = s_params(C, f)
        assert sum(abs(v) ** 2 for v in s.values()) == pytest.approx(1.0,
                                                                     abs=1e-9)


def test_coupling_peaks_at_center():
    c5 = abs(s_params(C, 5e9)["S41"])
    assert c5 > abs(s_params(C, 3e9)["S41"])
    assert c5 > abs(s_params(C, 7e9)["S41"])


def test_directivity_high_in_band():
    assert C.directivity_db(6e9) > 30
    assert C.directivity_db(5e9) == float("inf")


def test_insertion_loss():
    il = C.insertion_loss_db(5e9)
    assert il == pytest.approx(-10 * math.log10(1 - C.coupling ** 2))
    assert C.insertion_loss_db(8e9) < il
