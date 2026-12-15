import math

import numpy as np
import pytest

from thermal_via.model import Config, candidate_sites, optimize, solve, via_conductance_w_k


def small_config(**changes):
    values = dict(nx=9, ny=9, dx_m=.004, layer_count=3, board_thickness_m=.0016,
                  pad_center_xy=(4, 4), candidate_radius_cells=2, via_budget=3,
                  via_min_spacing_cells=2.0)
    values.update(changes)
    return Config(**values)


def test_barrel_conductance_uses_annular_copper_area_over_length():
    c = small_config()
    annulus = math.pi / 4 * ((c.via_drill_m + 2*c.via_plating_m)**2 - c.via_drill_m**2)
    assert via_conductance_w_k(c) == pytest.approx(c.k_copper_w_mk * annulus / c.board_thickness_m)
    assert 0.005 < via_conductance_w_k(c) < 0.007


def test_no_via_mesh_is_finite_hotter_than_ambient_and_energy_balanced():
    c = small_config()
    result = solve(c)
    assert np.isfinite(result.temperatures_c).all()
    assert result.junction_proxy_c > float(np.max(result.temperatures_c))
    assert result.pad_temperature_c > c.ambient_c
    assert result.heat_to_ambient_w == pytest.approx(c.power_w, rel=1e-8, abs=1e-8)


def test_candidate_sites_are_in_bounds_and_centered():
    sites = candidate_sites(small_config())
    assert (4, 4) in sites
    assert all(0 <= x < 9 and 0 <= y < 9 for x, y in sites)


def test_greedy_optimizer_lowers_junction_proxy_and_obeys_spacing():
    c = small_config()
    result, history = optimize(c)
    assert 0 < len(result.vias_xy) <= c.via_budget
    assert result.junction_proxy_c < history[0]["junction_proxy_c"]
    assert all(b["junction_proxy_c"] <= a["junction_proxy_c"] + 1e-8 for a, b in zip(history, history[1:]))
    assert all(math.dist(a, b) >= c.via_min_spacing_cells for i, a in enumerate(result.vias_xy) for b in result.vias_xy[i+1:])
    assert result.heat_to_ambient_w == pytest.approx(c.power_w, rel=1e-8, abs=1e-8)


def test_invalid_via_coordinates_are_rejected():
    with pytest.raises(ValueError):
        solve(small_config(), ((-1, 1),))
    with pytest.raises(ValueError):
        small_config(via_min_spacing_cells=.5).validate()

