import json
import math
import subprocess
import sys
from dataclasses import replace

import pytest
from scipy.special import ellipk

from cpw.__main__ import size_by_field
from cpw.elliptic import complete_elliptic_k, elliptic_ratio
from cpw.field import field_solution
from cpw.model import Geometry, Tolerances, evaluate, impedance_range, solve_gap, solve_width

BOARD = Geometry()


def ohms(**change):
    return evaluate(replace(BOARD, **change)).characteristic_impedance_ohm


def test_elliptic_integrals_match_scipy():
    for k in (0.0, 1e-6, 0.3, 0.5, 0.9, 0.999999):
        assert complete_elliptic_k(k) == pytest.approx(ellipk(k * k), rel=1e-11)
    assert complete_elliptic_k(1.0) == math.inf
    assert elliptic_ratio(0.5) == pytest.approx(ellipk(0.25) / ellipk(0.75), rel=1e-12)
    for bad in (-0.1, 1.1, math.nan):
        with pytest.raises(ValueError):
            complete_elliptic_k(bad)


def test_published_example():
    r = evaluate(Geometry(0.67, 0.20, 0.50, 4.2, 0.0, 10000.0))
    assert r.characteristic_impedance_ohm == pytest.approx(52.8, abs=0.15)
    assert r.effective_permittivity == pytest.approx(2.8346, abs=0.002)


def test_field_solver_against_an_exact_case():
    # Flat strips in empty space, with the bottom ground far away, have an exact answer.
    w, s, outer = 0.25, 0.55, 5.55
    k = w / s * math.sqrt((1 - (s / outer)**2) / (1 - (w / outer)**2))
    exact = 376.730313668 / 4 * ellipk(1 - k * k) / ellipk(k * k)
    z, er = field_solution(Geometry(0.5, 0.3, 40.0, 1.0, 0.0, 5.0))
    assert z == pytest.approx(exact, rel=0.006)
    assert er == pytest.approx(1)


def test_field_solver_has_settled_and_scales():
    z = field_solution(BOARD)[0]
    assert field_solution(BOARD, 0.0002)[0] == pytest.approx(z, rel=0.001)
    double = Geometry(*(2 * v if name != "relative_permittivity" else v for name, v in BOARD.__dict__.items()))
    assert field_solution(double)[0] == pytest.approx(z, rel=1e-6)
    assert evaluate(double).characteristic_impedance_ohm == pytest.approx(ohms(), rel=1e-12)


@pytest.mark.parametrize("change", [
    {}, {"copper_thickness_mm": 0.0}, {"copper_thickness_mm": 0.07}, {"copper_thickness_mm": 0.15}, {"gap_mm": 0.05},
    {"gap_mm": 0.12}, {"gap_mm": 0.3}, {"width_mm": 0.3}, {"width_mm": 1.5}, {"substrate_height_mm": 0.2},
    {"substrate_height_mm": 1.6}, {"relative_permittivity": 1.0}, {"relative_permittivity": 10.0}])
def test_formula_stays_near_the_field_solution(change):
    shape = replace(BOARD, **change)
    formula, (z, er) = evaluate(shape), field_solution(shape)
    assert -0.001 < formula.characteristic_impedance_ohm / z - 1 < 0.03
    assert formula.effective_permittivity == pytest.approx(er, rel=0.015)


def test_formula_reads_high_for_wide_gaps_and_narrow_grounds():
    errors = [ohms(gap_mm=g) / field_solution(replace(BOARD, gap_mm=g))[0] - 1 for g in (0.2, 0.5, 1.0, 2.0)]
    assert errors == sorted(errors)
    assert errors[2] > 0.045 and errors[3] > 0.08
    thin, wide = (Geometry(0.5, 0.3, 40.0, 1.0, 0.0, g) for g in (0.3, 5.0))
    assert evaluate(thin).characteristic_impedance_ohm == pytest.approx(field_solution(thin)[0], rel=0.03)
    assert evaluate(thin).characteristic_impedance_ohm > 1.05 * evaluate(wide).characteristic_impedance_ohm


def test_sizes_that_give_the_target():
    for target in (35.0, 50.0, 60.0):
        assert ohms(width_mm=solve_width(target)) == pytest.approx(target, abs=1e-9)
    for target in (35.0, 50.0, 58.0):
        assert ohms(gap_mm=solve_gap(target)) == pytest.approx(target, abs=1e-9)
    for solve, name in ((solve_width, "width"), (solve_gap, "gap")):
        size = size_by_field(solve, name, 50.0, BOARD)
        assert field_solution(replace(BOARD, **{f"{name}_mm": size}))[0] == pytest.approx(50, abs=0.05)
    assert size_by_field(solve_gap, "gap", 120.0, BOARD) is None


def test_unreachable_targets_say_what_is_possible():
    with pytest.raises(ValueError, match=r"no gap between 0\.005 and 5 mm gives 120 ohm; this board reaches 13\.\d to 6\d\.\d ohm"):
        solve_gap(120.0)
    with pytest.raises(ValueError, match="no width"):
        solve_width(1e6)
    for bad in (0, -5, math.nan, math.inf):
        with pytest.raises(ValueError, match="positive"):
            solve_width(bad)
    with pytest.raises(ValueError, match="bounds"):
        solve_width(50, BOARD, (1.0, 0.5))


def test_manufacturing_range():
    low, high = impedance_range()
    assert low == pytest.approx(ohms(width_mm=.695, gap_mm=.175, relative_permittivity=4.4, substrate_height_mm=.45))
    assert high == pytest.approx(ohms(width_mm=.645, gap_mm=.225, relative_permittivity=4.0, substrate_height_mm=.55))
    assert low < 46 and high > 54
    exact = impedance_range(BOARD, Tolerances(0, 0, 0))
    assert exact == pytest.approx((ohms(), ohms()))
    for bad in (Tolerances(math.nan), Tolerances(-1), Tolerances(0, 0, 1.0)):
        with pytest.raises(ValueError, match="tolerances must"):
            impedance_range(BOARD, bad)
    with pytest.raises(ValueError, match="positive"):
        impedance_range(BOARD, Tolerances(0.3))


@pytest.mark.parametrize("name", list(Geometry.__dataclass_fields__))
def test_bad_geometry_is_refused(name):
    for bad in (math.nan, math.inf, -0.1, 0.0 if name != "copper_thickness_mm" else -1.0):
        with pytest.raises(ValueError, match="geometry inputs|must be positive"):
            evaluate(replace(BOARD, **{name: bad}))


def test_command_line(tmp_path):
    run = subprocess.run([sys.executable, "-m", "cpw", "--output", str(tmp_path), "--target-ohm", "120", "--gap-mm", "2"],
                         check=True, capture_output=True, text=True)
    assert "WARNING: no gap" in run.stdout and "high for this shape" in run.stdout
    summary = json.loads((tmp_path / "summary.json").read_text())
    assert summary["gap_mm_for_target_with_other_geometry_fixed"] is None
    assert summary["width_mm_for_target_with_other_geometry_fixed"] > 0
    assert len((tmp_path / "geometry_sweep.csv").read_text().splitlines()) == 6401
    for option in (("--width-mm", "-1"), ("--target-ohm", "nan"), ("--etch-um", "500")):
        bad = subprocess.run([sys.executable, "-m", "cpw", "--output", str(tmp_path), *option], capture_output=True, text=True)
        assert bad.returncode == 2
