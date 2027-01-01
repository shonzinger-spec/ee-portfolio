import csv
import json
import math
from pathlib import Path
import subprocess
import sys

import numpy as np
import pytest

from rf_smith.design import describe_sensitivity, gamma, match_load, microstrip_impedance, part_order, reflection_at
from rf_smith.plot import path_points

ROOT = Path(__file__).resolve().parents[1]
F = 5.8e9
LOADS = [25 + 40j, 100 - 20j, 20 - 10j, 30 + 40j, 200 + 0j, 5 + 0j, 50 + 30j, 3 - 400j, 1000 + 900j]


def charge_solution(u, epsilon_r, strips=160):
    """Impedance and effective permittivity from the charge on the strip, by images in the slab (Silvester)."""
    # Strips narrow toward the edges, where charge crowds.
    edges = -u / 2 * np.cos(np.linspace(0, np.pi, strips + 1))
    centers, widths = (edges[1:] + edges[:-1]) / 2, np.diff(edges)

    def capacitance(er):
        k = (1 - er) / (1 + er)

        def integral(distance, offset):  # mean of ln(x^2 + d^2) over each strip
            def antiderivative(x):
                return x * np.log(x * x + distance**2 + 1e-300) - 2 * x + (2 * distance * np.arctan(x / distance) if distance else 0)
            return (antiderivative(offset + widths / 2) - antiderivative(offset - widths / 2)) / widths

        offset = centers[:, None] - centers[None, :]
        matrix = np.zeros_like(offset)
        for n in range(1, 2 if er == 1 else 200):
            matrix += k ** (n - 1) * (integral(2.0 * n, offset) - integral(2.0 * (n - 1), offset))
        charge = np.linalg.solve(matrix / (2 * np.pi * 8.8541878128e-12 * (er + 1)), np.ones(strips))
        return charge.sum()

    air, filled = capacitance(1.0), capacitance(epsilon_r)
    return 1 / (299_792_458.0 * math.sqrt(air * filled)), filled / air


@pytest.mark.parametrize("u", [0.3, 1.0, 2.25, 3.4, 10.0])
@pytest.mark.parametrize("epsilon_r", [1.0, 3.48, 9.8])
def test_microstrip_matches_a_field_solution(u, epsilon_r):
    z0, eeff = charge_solution(u, epsilon_r)
    m = microstrip_impedance(u * 1e-3, 1e-3, epsilon_r)
    assert m["z0_ohm"] == pytest.approx(z0, rel=.006)
    assert m["epsilon_eff"] == pytest.approx(eeff, rel=.006)
    assert m["phase_velocity_m_s"] == pytest.approx(299_792_458 / math.sqrt(m["epsilon_eff"]))


def circuit(solution, load, f):
    """Final impedance from the listed part values alone."""
    w, z = 2 * math.pi * f, load
    for place in part_order(solution):
        part = solution[place]
        own = 1j * w * part["value_h"] if part["type"] == "inductor" else 1 / (1j * w * part["value_f"])
        z = z + own if place == "series" else z * own / (z + own)
    return z


@pytest.mark.parametrize("load", LOADS)
@pytest.mark.parametrize("target", [50.0, 75.0])
def test_parts_bring_the_load_to_the_target(load, target):
    solutions = match_load(complex(load), F, target)["solutions"]
    assert solutions
    for s in solutions:
        assert circuit(s, load, F) == pytest.approx(target, rel=1e-6)
        assert complex(*s["final_ohm"]) == pytest.approx(target, rel=1e-6)
        assert all(v > 0 for place in part_order(s) for k, v in s[place].items() if k != "type")
        assert complex(*s["trajectory_ohm"][0]) == load and len(s["trajectory_ohm"]) == len(part_order(s)) + 1


def test_every_match_is_found():
    found = lambda z: sorted(s["topology"] for s in match_load(complex(z), F)["solutions"])
    assert found(25 + 40j) == ["series_then_shunt"] * 2 + ["shunt_then_series"] * 2
    assert found(20 - 10j) == ["series_then_shunt"] * 2
    assert found(200) == ["shunt_then_series"] * 2


@pytest.mark.parametrize("load, topology, kind", [
    (50 + 30j, "series_only", "capacitor"), (50 - 30j, "series_only", "inductor"),
    (1 / (.02 + .01j), "shunt_only", "inductor"), (1 / (.02 - .015j), "shunt_only", "capacitor")])
def test_one_part_is_used_when_it_is_enough(load, topology, kind):
    solutions = match_load(complex(load), F)["solutions"]
    assert solutions[0]["topology"] == topology
    assert solutions[0][topology.split("_")[0]]["type"] == kind
    assert sum(s["topology"].endswith("_only") for s in solutions) == 1


def test_matched_load_needs_nothing():
    solutions = match_load(50 + 0j, F)["solutions"]
    assert [s["topology"] for s in solutions] == ["direct_match"]


def test_example_values_by_hand():
    # 25 + j40 to 50: series reactance -15 leaves 25 + j25, whose admittance is 0.02 - j0.02.
    s = next(s for s in match_load(25 + 40j, F)["solutions"] if s["topology"] == "series_then_shunt" and s["shunt"]["type"] == "capacitor")
    w = 2 * math.pi * F
    assert s["series"]["value_f"] == pytest.approx(1 / (15 * w)) and s["shunt"]["value_f"] == pytest.approx(.02 / w)
    assert complex(*s["trajectory_ohm"][1]) == pytest.approx(25 + 25j)


@pytest.mark.parametrize("load", [25 + 40j, 25 - 40j])
def test_reflection_over_frequency(load):
    match = match_load(load, F)
    for s in match["solutions"]:
        for f in (4.9e9, F, 6.6e9):
            x = load.imag * (f / F if load.imag > 0 else F / f)
            z = circuit(s, 25 + 1j * x, f)
            assert reflection_at(s, match, f) == pytest.approx(abs((z - 50) / (z + 50)), abs=1e-9)
        off = {**s, "series": {k: v * 1.05 if k != "type" else v for k, v in s["series"].items()}}
        scale = (1.05, 1) if part_order(s)[0] == "series" else (1, 1.05)
        assert reflection_at(s, match, F, scale) == pytest.approx(reflection_at(off, match, F))


def test_sensitivity_edges_and_tolerance():
    match = match_load(25 + 40j, F)
    for s in match["solutions"]:
        d = describe_sensitivity(s, match)
        assert d["low_edge_hz"] < F < d["high_edge_hz"]
        for edge in (d["low_edge_hz"], d["high_edge_hz"]):
            assert reflection_at(s, match, edge) == pytest.approx(.1, abs=1e-3)
        inside = np.linspace(d["low_edge_hz"], d["high_edge_hz"], 50)[1:-1]
        assert reflection_at(s, match, inside).max() < .1
        corners = [reflection_at(s, match, F, (a, b)) for a in (.95, 1.05) for b in (.95, 1.05)]
        assert d["worst_reflection_with_tolerance"] == pytest.approx(max(corners)) and max(corners) > .02


def test_chart_paths_follow_the_circles():
    match = match_load(25 + 40j, F)
    for s in match["solutions"]:
        path = path_points(s, match)
        z = 50 * (1 + path) / (1 - path)
        first, second = z[:80], z[79:]
        for place, part in zip(part_order(s), (first, second)):
            kept = part.real if place == "series" else (1 / part).real
            np.testing.assert_allclose(kept, kept[0], rtol=1e-9)
            moved = part.imag if place == "series" else (1 / part).imag
            assert np.all(np.diff(moved) > 0) or np.all(np.diff(moved) < 0)
        assert abs(path[-1]) < 1e-9 and path[0] == pytest.approx(gamma(25 + 40j, 50))


@pytest.mark.parametrize("args", [(0, 1, 3), (1, math.nan, 3), (1, 1, .9), (1, 1, math.nan)])
def test_bad_board_is_refused(args):
    with pytest.raises(ValueError):
        microstrip_impedance(*args)


@pytest.mark.parametrize("args", [(0 + 5j, F), (complex(math.nan, 0), F), (25 + 0j, 0), (25 + 0j, F, math.nan), (-5 + 0j, F)])
def test_bad_match_is_refused(args):
    with pytest.raises(ValueError):
        match_load(*args)


def test_command_line(tmp_path):
    subprocess.run([sys.executable, "-m", "rf_smith", "--input", str(ROOT / "data/example.json"), "--output", str(tmp_path / "m.json"),
                    "--plot", str(tmp_path / "s.png")], cwd=ROOT, check=True, capture_output=True)
    result = json.loads((tmp_path / "m.json").read_text())
    assert result["microstrip"]["z0_ohm"] == pytest.approx(50.3, abs=.1)
    assert complex(*result["source_reflection_at_load"]) == pytest.approx((25 + 40j - 50) / (75 + 40j))
    rows = list(csv.reader((tmp_path / "sweep.csv").open()))
    assert len(rows) == 202 and len(rows[0]) == 5
    assert max(float(v) for v in rows[101][1:]) < 1e-5 and (tmp_path / "s.png").stat().st_size > 10_000
