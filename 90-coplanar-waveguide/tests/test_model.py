import math

import pytest

from cpw.elliptic import complete_elliptic_k, elliptic_ratio
from cpw.model import Geometry, evaluate, solve_gap, solve_width


def test_elliptic_agm_known_values_and_complement_symmetry():
    assert complete_elliptic_k(0.0) == pytest.approx(math.pi / 2.0)
    assert complete_elliptic_k(0.5) == pytest.approx(1.685750354812596, rel=1e-13)
    assert complete_elliptic_k(1.0) == math.inf
    assert elliptic_ratio(0.5) == pytest.approx(0.7817009613480557, rel=1e-12)


def test_zero_thickness_wide_ground_matches_published_example():
    result = evaluate(Geometry(0.67, 0.20, 0.50, 4.2, 0.0, 10000.0))
    assert result.characteristic_impedance_ohm == pytest.approx(52.8, abs=0.15)
    assert result.effective_permittivity == pytest.approx(2.8346, abs=0.002)


def test_finite_ground_and_thickness_change_nominal_result():
    ideal = evaluate(Geometry(0.67, 0.20, 0.50, 4.2, 0.0, 10000.0))
    corrected = evaluate(Geometry())
    assert corrected.characteristic_impedance_ohm < ideal.characteristic_impedance_ohm
    assert corrected.effective_permittivity < ideal.effective_permittivity
    assert corrected.sidewall_correction == pytest.approx(0.175)


def test_geometry_trends_and_inverse_sizing():
    nominal = Geometry()
    wider = evaluate(Geometry(0.75, nominal.gap_mm, nominal.substrate_height_mm,
                              nominal.relative_permittivity, nominal.copper_thickness_mm,
                              nominal.coplanar_ground_width_mm))
    wider_gap = evaluate(Geometry(nominal.width_mm, 0.24, nominal.substrate_height_mm,
                                  nominal.relative_permittivity, nominal.copper_thickness_mm,
                                  nominal.coplanar_ground_width_mm))
    assert wider.characteristic_impedance_ohm < evaluate(nominal).characteristic_impedance_ohm
    assert wider_gap.characteristic_impedance_ohm > evaluate(nominal).characteristic_impedance_ohm
    width = solve_width(50.0, nominal)
    gap = solve_gap(50.0, nominal)
    assert evaluate(Geometry(width, nominal.gap_mm, nominal.substrate_height_mm,
                             nominal.relative_permittivity, nominal.copper_thickness_mm,
                             nominal.coplanar_ground_width_mm)).characteristic_impedance_ohm == pytest.approx(50.0, abs=1e-8)
    assert evaluate(Geometry(nominal.width_mm, gap, nominal.substrate_height_mm,
                             nominal.relative_permittivity, nominal.copper_thickness_mm,
                             nominal.coplanar_ground_width_mm)).characteristic_impedance_ohm == pytest.approx(50.0, abs=1e-8)


@pytest.mark.parametrize("geometry", [
    Geometry(width_mm=0.0),
    Geometry(gap_mm=-0.1),
    Geometry(relative_permittivity=0.9),
    Geometry(copper_thickness_mm=-0.01),
    Geometry(width_mm=math.nan),
])
def test_invalid_geometry_is_rejected(geometry):
    with pytest.raises(ValueError):
        evaluate(geometry)


def test_inverse_sizing_rejects_unbracketed_target():
    with pytest.raises(ValueError, match="not bracketed"):
        solve_width(1e6, Geometry())
    with pytest.raises(ValueError, match="not bracketed"):
        solve_gap(1e6, Geometry())
