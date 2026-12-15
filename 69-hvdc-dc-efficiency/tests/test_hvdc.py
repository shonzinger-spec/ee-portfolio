"""Unit tests for the distribution efficiency model."""

import pytest

from hvdc import (ARCHITECTURES, HOURS_YEAR, RHO_CU, bus_current,
                  conductor_resistance, conversion_loss, efficiency_chain,
                  line_loss, total_annual_waste, waste_matrix)

P = 1.0e6
L = 50.0
A = 95.0


def test_conductor_resistance():
    assert conductor_resistance(L, A) == pytest.approx(
        2 * RHO_CU * L / (A * 1e-6), rel=1e-12)


def test_line_loss_voltage_advantage():
    ratio = line_loss(P, "380vdc", L, A) / line_loss(P, "48vdc", L, A)
    assert ratio == pytest.approx((48.0 / 380.0) ** 2, rel=1e-12)


def test_line_loss_area_scaling():
    assert line_loss(P, "48vdc", L, A / 4) == pytest.approx(
        4 * line_loss(P, "48vdc", L, A), rel=1e-12)


def test_bus_current():
    assert bus_current(P, "48vdc") == pytest.approx(P / 48.0)
    assert bus_current(P, "380vdc") == pytest.approx(P / 380.0)


def test_efficiency_ordering_and_chain():
    e = {a: efficiency_chain(a) for a in ARCHITECTURES}
    assert e["380vdc"] > e["48vdc"] > e["ac_multistage"]
    prod = 1.0
    for _n, s in ARCHITECTURES["380vdc"]["stages"]:
        prod *= s
    assert e["380vdc"] == pytest.approx(prod)


def test_conversion_loss_and_conservation():
    eta = efficiency_chain("48vdc")
    assert conversion_loss(P, "48vdc") == pytest.approx(P * (1 / eta - 1))
    w = total_annual_waste(P, "48vdc", L, A)
    assert w["input_w"] == pytest.approx(P + w["line_w"] + w["conv_w"])
    assert w["total_kwh"] == pytest.approx(
        (w["line_w"] + w["conv_w"]) * HOURS_YEAR / 1e3)


def test_waste_matrix_monotone_and_380_wins():
    Pv, Lv, Av, m48 = waste_matrix([1e5, 1e6, 1e7], [10.0, 50.0],
                                   [25.0, 95.0, 240.0], "48vdc")
    _P, _L, _A, m380 = waste_matrix([1e5, 1e6, 1e7], [10.0, 50.0],
                                    [25.0, 95.0, 240.0], "380vdc")
    assert m48.shape == (3, 2, 3)
    assert (m380 < m48).all()
    assert (m48[:, :, 1] < m48[:, :, 0]).all()      # more copper -> less
    assert (m48[1, :, :] > m48[0, :, :]).all()      # more load -> more
