"""Unit tests for the fiber/EDFA/link/BER models."""

import math

import pytest

from fiber_link import EDFA, Link, Span, ber_curve, ber_from_osnr_db, \
    ber_from_q, q_from_osnr_db
from fiber_link.edfa import B0_HZ, H, NU
from fiber_link.link import dbm_to_w, w_to_dbm


def test_span_loss_components():
    s = Span(80.0)
    assert s.loss_db() == pytest.approx(0.20 * 80 + 0.08 * 8 + 0.5)
    s2 = Span(100.0, splices=0, connector_loss_db=0.0)
    assert s2.loss_db() == pytest.approx(20.0)


def test_span_dispersion_and_pmd():
    s = Span(80.0)
    assert s.chromatic_dispersion_ps_nm() == pytest.approx(17.0 * 80)
    assert s.pmd_ps() == pytest.approx(0.1 * math.sqrt(80.0))


def test_edfa_ase_formula():
    e = EDFA(gain_db=17.14, noise_figure_db=4.5)
    g = 10 ** (17.14 / 10)
    expect = 2 * 10 ** 0.45 * H * NU * B0_HZ * (g - 1)
    assert e.ase_power_w() == pytest.approx(expect)
    assert e.n_sp == pytest.approx(10 ** 0.45)


def test_dbm_w_roundtrip():
    assert w_to_dbm(dbm_to_w(-21.0)) == pytest.approx(-21.0)
    assert dbm_to_w(0.0) == pytest.approx(1e-3)


def test_link_budget_and_margin():
    link = Link(tx_power_dbm=0.0, n_spans=10, span=Span(80.0),
                bitrate_gbps=2.5, linewidth_nm=0.01, sensitivity_dbm=-21.0)
    r = link.result()
    assert r.raw_loss_db == pytest.approx(10 * 17.14)
    assert r.rx_power_dbm == pytest.approx(0.0)      # EDFAs restore power
    assert r.margin_db == pytest.approx(r.rx_power_dbm - r.disp_penalty_db
                                        + 21.0)
    assert r.n_spans == 10 and r.total_km == pytest.approx(800.0)


def test_osnr_cascade_analytic():
    link = Link(tx_power_dbm=0.0, n_spans=10, span=Span(80.0),
                bitrate_gbps=2.5)
    r = link.result()
    span_lin = dbm_to_w(0.0) / link.edfa.ase_power_w()
    assert r.osnr_db == pytest.approx(10 * math.log10(span_lin / 10))
    # strictly decreasing in span count
    vals = [Link(tx_power_dbm=0.0, n_spans=n, span=Span(80.0),
                 bitrate_gbps=2.5).result().osnr_db for n in range(1, 8)]
    assert all(a > b for a, b in zip(vals, vals[1:]))


def test_dispersion_reach_and_penalty():
    link = Link(tx_power_dbm=0.0, n_spans=10, span=Span(80.0),
                bitrate_gbps=10.0, linewidth_nm=0.01)
    reach = link.dispersion_limited_reach_km()
    assert reach == pytest.approx((1e12 / 10e9) / (17.0 * 0.01))
    r = link.result()
    d_tau = r.cd_ps_nm * 0.01
    t_bit = 1e12 / 10e9
    assert r.disp_penalty_db == pytest.approx(5 * math.log10(1 + (d_tau / t_bit) ** 2))


def test_pmd_quadrature_over_link():
    r = Link(tx_power_dbm=0.0, n_spans=10, span=Span(80.0),
             bitrate_gbps=2.5).result()
    assert r.pmd_ps == pytest.approx(0.1 * math.sqrt(800.0))


def test_ber_model():
    assert ber_from_q(0.0) == pytest.approx(0.5)
    assert ber_from_q(7.5) < 1e-12
    assert ber_from_q(7.0) == pytest.approx(1.28e-12, rel=0.01)
    assert q_from_osnr_db(20.0) == pytest.approx(10.0)
    assert ber_from_osnr_db(20.0) < 1e-22
    # rule of thumb: ~17 dB OSNR -> BER ~1e-12
    assert 1e-13 < ber_from_osnr_db(17.0) < 1e-11


def test_ber_curve_monotonic():
    sweep = [-20, -10, 0, 10]
    bers = ber_curve(sweep, Link(tx_power_dbm=0.0, n_spans=10, span=Span(80.0),
                                 bitrate_gbps=2.5, linewidth_nm=0.01))
    assert all(a > b for a, b in zip(bers, bers[1:]))
    assert bers[0] > 1e-3
    assert bers[-1] < 1e-12
