import math

import pytest

from rf_smith.design import gamma, match_load, microstrip_impedance


def test_microstrip_outputs_physical_values_on_both_wheeler_branches():
    narrow = microstrip_impedance(0.5e-3, 0.8e-3, 3.48)
    wide = microstrip_impedance(4e-3, 0.8e-3, 3.48)
    assert narrow["width_height_ratio"] < 3.3
    assert wide["width_height_ratio"] > 3.3
    assert 40 < narrow["z0_ohm"] < 120
    assert 5 < wide["z0_ohm"] < narrow["z0_ohm"]
    assert 1 < narrow["epsilon_eff"] < 3.48


@pytest.mark.parametrize("load", [complex(25, 40), complex(100, -20), complex(50, 0)])
def test_match_solutions_terminate_at_target(load):
    result = match_load(load, 5.8e9)
    assert result["status"] == "feasible"
    for solution in result["solutions"]:
        final = complex(*solution["final_ohm"])
        assert abs(final - 50) < 1e-6
        for element in (solution.get("series"), solution.get("shunt")):
            if element:
                assert next(v for k, v in element.items() if k.startswith("value_")) > 0


def test_invalid_geometry_rejected():
    with pytest.raises(ValueError):
        microstrip_impedance(0, 0.8e-3, 3.48)


def test_gamma_at_match_is_zero():
    assert gamma(50 + 0j, 50) == 0j


def test_series_first_branch_matches_low_resistance_loads():
    # 20 - j10 ohm: R < 50 and G > 1/50, so only the series-first L network exists.
    low = match_load(complex(20, -10), 5.8e9)
    assert {s["topology"] for s in low["solutions"]} == {"series_then_shunt"}
    # 30 + j40 ohm: both L-network orientations are feasible.
    both = match_load(complex(30, 40), 5.8e9)
    assert {s["topology"] for s in both["solutions"]} == {"series_then_shunt", "shunt_then_series"}
    for s in low["solutions"] + both["solutions"]:
        assert abs(complex(*s["final_ohm"]) - 50) < 1e-6
