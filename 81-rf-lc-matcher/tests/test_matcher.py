"""Unit tests for the L/Pi/T synthesis and VSWR routines."""

import math

import pytest

from matcher import (Network, build_l, build_pi, build_t, series_component,
                     series_reactance, shunt_component, shunt_susceptance,
                     solve_l, solve_pi, solve_t, vswr, z_in_l, z_in_pi,
                     z_in_t)

F0 = 2.4e9
Z0 = 50.0
ZL = complex(30.0, 40.0)


def test_solve_l_series_first_matches():
    s = solve_l(ZL, Z0)
    assert s["series_first"] is True
    z = z_in_l(s["x_series"], s["b_shunt"], ZL, True)
    assert abs(z - Z0) < 1e-9
    assert s["q"] == pytest.approx(math.sqrt(Z0 / 30.0 - 1))


def test_solve_l_shunt_first_for_high_r():
    s = solve_l(complex(120.0, -50.0), Z0)
    assert s["series_first"] is False
    z = z_in_l(s["x_series"], s["b_shunt"], complex(120.0, -50.0), False)
    assert abs(z - Z0) < 1e-9


def test_solve_pi_reactive_load_matches():
    s = solve_pi(ZL, Z0, 20.0)
    z = z_in_pi(s["b_src"], s["x_series"], s["b_load"], ZL)
    assert abs(z - Z0) < 1e-9
    assert s["q2"] == pytest.approx(math.sqrt(Z0 / 20.0 - 1))


def test_solve_pi_rejects_bad_rv():
    with pytest.raises(ValueError):
        solve_pi(ZL, Z0, 60.0)      # not below Z0
    with pytest.raises(ValueError):
        solve_pi(ZL, Z0, 100.0)     # not below 1/G


def test_solve_t_absorbs_load_reactance():
    s = solve_t(ZL, Z0, 150.0)
    z = z_in_t(s["x_src"], s["b_shunt"], s["x_load"], ZL)
    assert abs(z - Z0) < 1e-9
    assert s["x_load"] + ZL.imag == pytest.approx(s["q1"] * ZL.real)


def test_solve_t_rejects_bad_rv():
    with pytest.raises(ValueError):
        solve_t(ZL, Z0, 40.0)       # not above R_L


def test_network_z_in_at_design_freq():
    for net in (build_l(ZL, Z0, F0), build_pi(ZL, Z0, 20.0, F0),
                build_t(ZL, Z0, 150.0, F0)):
        assert abs(net.z_in(F0) - Z0) < 1e-9
        assert net.vswr(F0) < 1.0001


def test_component_scaling_laws():
    # inductor: X scales linearly with f; capacitor: inversely
    assert series_reactance(10.0, 2 * F0, F0) == pytest.approx(20.0)
    assert series_reactance(-10.0, 2 * F0, F0) == pytest.approx(-5.0)
    assert shunt_susceptance(0.01, 2 * F0, F0) == pytest.approx(0.02)
    assert shunt_susceptance(-0.01, 2 * F0, F0) == pytest.approx(-0.005)
    kind, val = series_component(-15.5, F0)
    assert kind == "C" and val > 0
    kind, val = shunt_component(0.0163, F0)
    assert kind == "C" and val > 0


def test_vswr_formula():
    assert vswr(50.0, 50.0) == pytest.approx(1.0)
    assert vswr(ZL, Z0) == pytest.approx(3.0)      # |Gamma| = 0.5
    assert vswr(complex(0.0, 0.0), Z0) == float("inf")
