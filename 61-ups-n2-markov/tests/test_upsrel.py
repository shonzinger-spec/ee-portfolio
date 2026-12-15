"""Unit tests for the CTMC reliability model."""

import math

import numpy as np
import pytest

from upsrel import (Params, blackout_exceed_prob, build_Q,
                    closed_form_p_down, p_down, single_module_unavailability,
                    steady_state)


def test_q_structure():
    p = Params()
    q = build_Q(p)
    assert q.shape == (p.m + 1, p.m + 1)
    assert np.allclose(q.sum(axis=1), 0, atol=1e-15)
    assert q[0, 1] == pytest.approx(p.m * p.lam)
    assert q[1, 0] == pytest.approx(p.mu)


def test_steady_state_valid():
    p = Params()
    pi = steady_state(build_Q(p))
    assert pi.sum() == pytest.approx(1.0)
    assert np.allclose(pi @ build_Q(p), 0, atol=1e-12)
    assert (pi >= -1e-15).all()


def test_p_down_matches_closed_form():
    p = Params()
    pd, pi = p_down(p)
    assert pd == pytest.approx(closed_form_p_down(p), rel=1e-6)
    assert pd == pytest.approx(pi[p.fail_from:].sum())


def test_redundancy_monotonic():
    p0 = Params(n_needed=4, extra=0)
    p1 = Params(n_needed=4, extra=1)
    p2 = Params(n_needed=4, extra=2)
    d0, _ = p_down(p0)
    d1, _ = p_down(p1)
    d2, _ = p_down(p2)
    assert d2 < d1 < d0


def test_mttr_scaling():
    p = Params()
    ps = Params(mttr_h=p.mttr_h * 6)
    d, _ = p_down(p)
    ds, _ = p_down(ps)
    assert 100 < ds / d < 450          # ~6^3


def test_single_module_and_blackout():
    p = Params()
    assert single_module_unavailability(p) == pytest.approx(
        p.lam / (p.lam + p.mu))
    assert blackout_exceed_prob(p) == pytest.approx(
        math.exp(-p.battery_h / p.mean_outage_h))
