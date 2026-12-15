import numpy as np
import pytest

from rf_networks import (Substrate, coupled_line_s, coupled_microstrip,
                         optimize_networks, single_microstrip, wilkinson_s)


def test_single_microstrip_physical_ranges_and_width_trend():
    z_narrow, eps_narrow = single_microstrip(0.5, 3.48)
    z_wide, eps_wide = single_microstrip(2.0, 3.48)
    assert z_narrow > z_wide > 0
    assert 1 < eps_narrow < 3.48 and 1 < eps_wide < 3.48


def test_coupled_microstrip_even_odd_impedances_are_physical():
    ze, zo, ee, eo = coupled_microstrip(1.5, 0.2, 3.48)
    assert ze > zo > 0
    assert 1 < ee < 3.48 and 1 < eo < 3.48


def test_ideal_tEM_coupler_is_reciprocal_and_lossless():
    s = coupled_line_s(2.4e9, 2.4e9, 1.99, 0.16, Substrate())
    assert s.shape == (4, 4)
    assert np.allclose(s, s.T, atol=1e-12)
    assert np.allclose(s.conj().T @ s, np.eye(4), atol=1e-12)
    assert abs(abs(s[2, 0]) - 10 ** (-10 / 20)) < 0.02


def test_wilkinson_center_split_match_and_isolation():
    substrate = Substrate()
    # Optimized line width is calculated by the design search below; standard 70.7 ohm.
    from rf_networks import _width_for_z
    width = _width_for_z(np.sqrt(2) * substrate.zref_ohm, substrate.er)
    s = wilkinson_s(2.4e9, 2.4e9, width, substrate, isolation_ohm=100.0)
    assert abs(s[0, 0]) < 1e-10
    assert abs(abs(s[1, 0]) - 1 / np.sqrt(2)) < 1e-10
    assert abs(abs(s[2, 0]) - 1 / np.sqrt(2)) < 1e-10
    assert abs(s[1, 2]) < 1e-10
    assert np.allclose(s, s.T, atol=1e-12)
    assert np.linalg.svd(s, compute_uv=False).max() <= 1 + 1e-12


def test_optimizer_hits_center_frequency_targets_and_frequency_sweeps():
    result = optimize_networks(points=13)
    assert len(result["coupler_rows"]) == len(result["divider_rows"]) == 13
    center = 6
    assert abs(result["coupler_rows"][center]["coupling_error_db"]) < 0.2
    assert abs(result["coupler_design"]["system_impedance_ohm"] - 50) < 2
    row = result["divider_rows"][center]
    assert row["s11_db"] < -100
    assert abs(row["output1_db"] + 3.0103) < 0.01
    assert abs(row["output2_db"] + 3.0103) < 0.01
    assert np.isfinite([r["through_db"] for r in result["coupler_rows"]]).all()


def test_invalid_geometry_and_frequency_are_rejected():
    with pytest.raises(ValueError):
        coupled_microstrip(0.01, 0.2, 3.48)
    with pytest.raises(ValueError):
        wilkinson_s(0.0, 2.4e9, 1.2, Substrate())
