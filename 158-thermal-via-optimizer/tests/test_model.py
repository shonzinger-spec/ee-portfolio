import csv
import itertools
import json
import math
import subprocess
import sys
from dataclasses import fields, replace
from pathlib import Path

import numpy as np
import pytest

from thermal_via.model import Config, Search, even_pattern, load, optimize, sites, solve, via_segment_w_k

ROOT = Path(__file__).resolve().parents[1]
CFG = load(ROOT / "examples/demo.json")
SMALL = replace(CFG, nx=9, ny=9, pad_x_cells=5, pad_y_cells=3, search_cells=5, cell_m=.003, via_spacing_m=.003, via_budget=3)


def stack(c, conductance):
    """Board heated evenly all over: every layer has one temperature, so it is a simple chain of resistances."""
    area = c.nx * c.ny * c.cell_m**2
    top, bottom = c.top_convection_w_m2k * area, c.chassis_contact_w_m2k * area
    down = 1 / ((c.layer_count - 1) / conductance + 1 / bottom)
    return c.power_w / (top + down)


def test_heat_through_the_board_by_hand():
    c = replace(CFG, nx=5, ny=7, pad_x_cells=5, pad_y_cells=7, search_cells=3, layer_count=4, top_convection_w_m2k=200.0)
    area = 35 * c.cell_m**2
    sheet = .3 * area * 3 / .0016
    r = solve(c)
    assert r.pad_max_c == pytest.approx(25 + stack(c, sheet)) and r.junction_c == pytest.approx(r.pad_max_c + 24)
    assert r.temperatures_c[-1] == pytest.approx(25 + (12 - 200 * area * (r.pad_max_c - 25)) / (500 * area))
    barrel = 385 * math.pi / 4 * (.00035**2 - .0003**2) / .0016
    full = solve(c, tuple((x, y) for x in range(5) for y in range(7)))
    assert via_segment_w_k(c) == pytest.approx(3 * barrel) and full.pad_max_c == pytest.approx(25 + stack(c, sheet + 35 * 3 * barrel))


def test_spreading_along_the_board_against_the_exact_fin_formula():
    # A heated strip right across the board, with layers so well joined that the board acts as one cooling fin.
    c = replace(CFG, nx=121, ny=3, pad_x_cells=21, pad_y_cells=3, search_cells=1, layer_count=2, k_fr4_w_mk=1e4, cell_m=.0005, top_convection_w_m2k=100.0)
    sheet, h, a, half = 2 * 385 * 35e-6, 600.0, 21 * .0005 / 2, 121 * .0005 / 2
    m, flux = math.sqrt(h / sheet), 12 / (21 * 3 * .0005**2)
    middle = flux / h * (1 - math.sinh(m * (half - a)) / math.sinh(m * half))
    edge = flux / h * math.sinh(m * a) / math.sinh(m * half)
    t = solve(c).temperatures_c[0, 1]
    assert t[60] - 25 == pytest.approx(middle, rel=.002) and t[0] - 25 == pytest.approx(edge, rel=.002)


def test_symmetry_and_energy():
    r = solve(CFG)
    assert r.heat_out_w == pytest.approx(12) and r.temperatures_c == pytest.approx(r.temperatures_c[:, ::-1, ::-1]) and r.temperatures_c == pytest.approx(r.temperatures_c.transpose(0, 2, 1))
    one = solve(CFG, ((20, 30),))
    assert one.heat_out_w == pytest.approx(12) and one.junction_c == pytest.approx(solve(CFG, ((30, 20),)).junction_c)
    drop = [abs(x.temperatures_c[0, 30, 20] - x.temperatures_c[1, 30, 20]) for x in (one, r)]
    assert drop[0] < .7 * drop[1]  # the via also joins the inner layer


def test_result_does_not_depend_much_on_the_cell_size():
    fine = replace(CFG, cell_m=.0005, nx=102, ny=102, pad_x_cells=22, pad_y_cells=22, search_cells=34)
    assert solve(fine).junction_c == pytest.approx(solve(CFG).junction_c, abs=.5)
    for side in (3, 5):
        coarse = even_pattern(CFG, side)
        assert solve(fine, tuple((2 * x, 2 * y) for x, y in coarse)).junction_c == pytest.approx(solve(CFG, coarse).junction_c, abs=2.5)


def test_quick_search_gives_the_same_temperatures_as_the_full_solution():
    search, rng = Search(SMALL), np.random.default_rng(158)
    places = sites(SMALL)
    assert places[0] == (2, 2) and places[-1] == (6, 6) and len(places) == 25
    for count in (0, 1, 4, 9):
        chosen = [int(k) for k in rng.choice(25, count, replace=False)]
        pattern = tuple(places[k] for k in chosen)
        hot = solve(SMALL, pattern).pad_max_c - 25
        assert search.hottest(chosen) == pytest.approx(hot, rel=1e-9)
        value, k = search.best_addition(chosen)
        every = [solve(SMALL, (*pattern, p)).pad_max_c - 25 for p in places if p not in pattern]
        assert value == pytest.approx(min(every), rel=1e-9) and search.hottest([*chosen, k]) == pytest.approx(value, rel=1e-9)


@pytest.mark.parametrize(("spacing", "miss"), [(.003, 1e-5), (.005, 1.2)])  # with holes further apart it can miss by a degree
def test_search_against_every_pattern_on_a_small_board(spacing, miss):
    c = replace(SMALL, via_spacing_m=spacing)
    search, history = Search(c), optimize(c)
    for n in range(1, 4):
        allowed = (p for p in itertools.combinations(range(25), n) if all(math.dist(search.sites[a], search.sites[b]) * .003 >= spacing for a, b in itertools.combinations(p, 2)))
        best = min(search.hottest(list(p)) for p in allowed)
        assert history[n].pad_max_c - 25 == pytest.approx(best, abs=miss) and len(history[n].vias) == n


def test_demo():
    history = optimize(CFG)
    t = [r.junction_c for r in history]
    assert len(t) == 26 and all(b < a for a, b in zip(t, t[1:])) and [len(set(r.vias)) for r in history] == list(range(26))
    assert t[0] == pytest.approx(194.97, abs=.01) and t[1] == pytest.approx(180.64, abs=.01) and t[8] < 151 and t[25] < 127.7
    for side in range(1, 6):
        assert t[side**2] <= solve(CFG, even_pattern(CFG, side)).junction_c + 1e-9
    assert all(math.dist(a, b) >= 1 for a, b in itertools.combinations(history[-1].vias, 2))
    under = sum(abs(x - 25) <= 5 and abs(y - 25) <= 5 for x, y in history[-1].vias)
    assert under == 25


def test_search_stops_when_there_is_no_room():
    history = optimize(replace(SMALL, search_cells=3, via_spacing_m=.0061, via_budget=9))
    assert 1 < len(history) < 6 and optimize(replace(SMALL, via_budget=0))[0].vias == ()


def test_even_pattern():
    assert even_pattern(CFG, 1) == ((25, 25),) and even_pattern(CFG, 3) == tuple((x, y) for y in (21, 25, 29) for x in (21, 25, 29))


def test_bad_input_is_refused():
    for f in fields(Config):
        for bad in (math.nan, True, *([] if f.name == "ambient_c" else [-1])):
            with pytest.raises(ValueError, match=f.name):
                replace(CFG, **{f.name: bad})
        if isinstance(getattr(CFG, f.name), int):
            with pytest.raises(ValueError, match="whole number"):
                replace(CFG, **{f.name: 2.5})
    for change in ({"pad_x_cells": 10}, {"pad_y_cells": 53}, {"search_cells": 18}, {"cell_m": .0003}, {"layer_count": 1}, {"nx": 1}, {"k_fr4_w_mk": 0}):
        with pytest.raises(ValueError):
            replace(CFG, **change)
    for vias in (((1, 1), (1, 1)), ((51, 0),), ((0, -1),)):
        with pytest.raises(ValueError, match="vias"):
            solve(CFG, vias)


def test_command_line(tmp_path):
    small = {"nx": 15, "ny": 15, "pad_x_cells": 5, "pad_y_cells": 5, "search_cells": 7, "via_budget": 4}
    (tmp_path / "c.json").write_text(json.dumps(small))
    command = [sys.executable, "-m", "thermal_via", "--out", str(tmp_path), "--config"]
    subprocess.run([*command, str(tmp_path / "c.json")], check=True, capture_output=True)
    with (tmp_path / "optimization_history.csv").open() as f:
        rows = list(csv.DictReader(f))
    best = optimize(Config(**small))
    assert [float(r["junction_proxy_c"]) for r in rows] == pytest.approx([r.junction_c for r in best], abs=1e-4)
    assert [bool(r["even_grid_c"]) for r in rows] == [False, True, False, False, True]
    summary = json.loads((tmp_path / "summary.json").read_text())
    assert summary["vias"] == 4 and summary["first_via_helps_c"] > summary["last_via_helps_c"] > 0
    with (tmp_path / "via_pattern.csv").open() as f:
        assert sorted((float(r["x_mm"]), float(r["y_mm"])) for r in csv.DictReader(f)) == sorted((x - 7, y - 7) for x, y in best[-1].vias)
    assert len((tmp_path / "temperature_mesh.csv").read_text().splitlines()) == 676
    for name in ("optimization.png", "temperature_map.png"):
        assert (tmp_path / name).read_bytes().startswith(b"\x89PNG")
    (tmp_path / "bad.json").write_text('{"nx": 15.5}')
    r = subprocess.run([*command, str(tmp_path / "bad.json")], capture_output=True, text=True)
    assert r.returncode == 2 and "Traceback" not in r.stderr
