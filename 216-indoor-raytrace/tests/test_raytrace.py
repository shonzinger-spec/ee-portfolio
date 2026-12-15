import math

import numpy as np
import pytest

from raytrace import Config, Wall, free_space_field, knife_edge_loss_db, segment_intersection, simulate_grid, trace_link


def test_segment_intersection_crossing_parallel_and_endpoint_cases():
    assert segment_intersection((0, 0), (2, 0), (1, -1), (1, 1)) is not None
    assert segment_intersection((0, 0), (2, 0), (0, 1), (2, 1)) is None
    assert segment_intersection((0, 0), (1, 0), (1, 0), (1, 1)) is None


def test_free_space_field_matches_friis_power():
    wavelength, distance = 0.05, 4.0
    field = free_space_field(distance, wavelength)
    assert abs(field) ** 2 == pytest.approx((wavelength / (4 * math.pi * distance)) ** 2)


def test_finite_wall_image_source_reflection_is_counted():
    wall = Wall((1, -1), (1, 1), 8, 0.5, math.pi, "reflector")
    result = trace_link((0, 0), (0, 2), (wall,), wavelength_m=0.05, eirp_w=0.1)
    assert result["reflection_paths"] == 1
    assert result["blocked_wall_count"] == 0
    assert np.isfinite(result["power_dbm"])


def test_knife_edge_loss_is_finite_and_increases_with_excess():
    values = [knife_edge_loss_db(x, 0.05) for x in (0.0, 0.01, 0.05, 0.2)]
    assert all(np.isfinite(values))
    assert all(value >= 0 for value in values)
    assert values == sorted(values)


def test_unobstructed_path_matches_friis_received_power():
    result = trace_link((0, 0), (3, 4), (), wavelength_m=0.05, eirp_w=0.1)
    expected = 0.1 * (0.05 / (4 * math.pi * 5)) ** 2
    assert result["power_w"] == pytest.approx(expected)
    assert result["los"]


def test_grid_is_deterministic_finite_and_has_sinr_for_all_points():
    wall = Wall((1, 0), (1, 3), 8, 0.5, math.pi, "test wall")
    config = Config(width_m=4, height_m=3, grid_m=1, serving_ap=(0, 1),
                    interferer_ap=(4, 2), walls=(wall,))
    first = simulate_grid(config)
    second = simulate_grid(config)
    assert len(first["rows"]) == 20
    assert first["rows"] == second["rows"]
    assert all(np.isfinite([r["signal_dbm"], r["interference_dbm"], r["sinr_db"]]).all()
               for r in first["rows"])
    assert first["summary"]["diffraction_share"] > 0
