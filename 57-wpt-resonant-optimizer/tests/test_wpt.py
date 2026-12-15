"""Unit tests for the WPT resonant model."""

import numpy as np
import pytest

from wpt import (L1, L2, W0, c_lcc2, c_lcc_f, c_lcc_p, c_ss1, c_ss2,
                 eff_ss_analytic, mutual, solve_lcc, solve_ss, sweep_cap,
                 sweep_k)

RL = 12.0
K = 0.3


def test_mutual_formula():
    assert mutual(K) == pytest.approx(K * np.sqrt(L1 * L2))


def test_tuning_formulas():
    assert c_ss1() == pytest.approx(1 / (W0 ** 2 * L1))
    assert c_ss2() == pytest.approx(1 / (W0 ** 2 * L2))
    assert c_lcc_f() == pytest.approx(1 / (W0 ** 2 * 50e-6))
    assert c_lcc_p() == pytest.approx(1 / (W0 ** 2 * (50e-6 + L1)))
    assert c_lcc2() == pytest.approx(1 / (W0 ** 2 * L2))


def test_ss_matches_analytic_efficiency():
    r = solve_ss(K, c_ss1(), c_ss2(), RL)
    assert r["eff"] == pytest.approx(eff_ss_analytic(K, RL), rel=5e-3)
    assert 2.5e3 < r["p_out"] < 3.2e3
    assert r["p_in"] == pytest.approx(r["p_out"] / r["eff"])


def test_efficiency_monotone_in_k():
    s = sweep_k("ss", RL, (0.1, 0.2, 0.3, 0.4, 0.5))
    assert all(np.diff(s["eff"]) > 0)
    s = sweep_k("lcc", RL, (0.1, 0.2, 0.3, 0.4, 0.5))
    assert all(np.diff(s["eff"]) > 0)


def test_lcc_flatter_power_than_ss():
    p_ss = np.array(sweep_k("ss", RL)["p_out"])
    p_lcc = np.array(sweep_k("lcc", RL)["p_out"])
    assert p_lcc.max() / p_lcc.min() < p_ss.max() / p_ss.min()


def test_cap_sweeps_peak_at_nominal():
    s = sweep_cap("ss", "c1", RL, K)
    assert s["factor"][int(np.argmax(s["p_out"]))] == 1.0
    s = sweep_cap("ss", "c2", RL, K)
    assert s["factor"][int(np.argmax(s["eff"]))] == 1.0
    s = sweep_cap("lcc", "c2", RL, K)
    assert s["factor"][int(np.argmax(s["eff"]))] == 1.0
