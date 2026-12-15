import numpy as np
import pytest

from pdn.model import Capacitor, Network, analyze, demo_network, impedance


def test_series_rlc_self_resonance_minimum_is_near_esr():
    c, l, r = 1e-6, 1e-9, 0.02
    f0 = 1 / (2 * np.pi * np.sqrt(l * c))
    z = impedance(np.array([f0]), r, l, c)
    assert abs(z[0]) == pytest.approx(r, rel=1e-12)


def test_parallel_identical_branches_halve_impedance():
    n = Network((Capacitor("a", 1e-6, .02, 1e-9), Capacitor("b", 1e-6, .02, 1e-9)), .2, 0, 1e-6,
                f_min_hz=1e5, f_max_hz=1e6)
    r = analyze(n)
    branch = impedance(r["frequency_hz"], .02, 1e-9, 1e-6)
    plane = impedance(r["frequency_hz"], .2, 0, 1e-6)
    assert np.allclose(r["impedance_complex"], 1 / (2 / branch + 1 / plane), rtol=1e-12)


def test_demo_sweeps_through_one_ghz_and_finds_antiresonance():
    n = demo_network()
    result = analyze(n)
    assert result["frequency_hz"][-1] == 1e9
    assert len(result["peaks"]) >= 1
    assert all(p["prominence_db"] >= 1 for p in result["peaks"])
    assert all(np.isfinite(result["impedance_ohm"]))


def test_capacitor_rejects_nonphysical_parameters():
    with pytest.raises(ValueError):
        Capacitor("bad", 0, .01, 1e-9)
    with pytest.raises(ValueError):
        Capacitor("bad", 1e-6, .01, -1e-9)


def test_network_rejects_sweep_above_one_ghz():
    with pytest.raises(ValueError):
        Network((Capacitor("a", 1e-6, .01, 1e-9),), .1, 0, 1e-9, f_max_hz=1.1e9)


def test_capacitor_count_scales_parallel_admittance():
    one = Network((Capacitor("x", 1e-6, .03, .8e-9, count=1),), .2, .4e-9, 2e-9, f_min_hz=1e6, f_max_hz=2e6)
    two = Network((Capacitor("x", 1e-6, .03, .8e-9, count=2),), .2, .4e-9, 2e-9, f_min_hz=1e6, f_max_hz=2e6)
    assert np.all(analyze(two)["impedance_ohm"] < analyze(one)["impedance_ohm"])
