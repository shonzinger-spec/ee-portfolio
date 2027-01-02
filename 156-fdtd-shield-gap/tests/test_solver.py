import csv
import json
import math
import subprocess
import sys
from dataclasses import fields, replace
from pathlib import Path

import numpy as np
import pytest

from fdtd.io import write_study
from fdtd.solver import C0, EPS0, MU0, Config, outside, shielding_db, simulate, walls

ROOT = Path(__file__).resolve().parents[1]
SMALL = Config(nx=140, ny=110, dx_m=.01, frequency_hz=5e8, enclosure=(30, 100, 20, 88), gap_width_cells=7, source_xy=(60, 50),
               far_probe_xy=(125, 54), probe_stride=7, settle_tolerance=.005)
OMEGA = 2 * math.pi * 5e8
CURRENT = 1e-3 * .01**2  # A through the one source cell


@pytest.fixture(scope="module")
def results():
    return {box: simulate(SMALL, box) for box in ("none", "open", "closed")}


def hankel_size(x):
    """|H0(x)| from its integral: (2/pi) |integral of exp(-i x cosh t)|, on a turned path where it dies out."""
    t = np.linspace(0, 12, 200001)
    path = t - 1j * np.pi / 2 * np.tanh(t)
    step = 1 - 1j * np.pi / 2 / np.cosh(t)**2
    f = np.exp(-1j * x * np.cosh(path)) * step
    return 2 / math.pi * abs(np.sum((f[1:] + f[:-1]) / 2) * (t[1] - t[0]))


def test_open_space_matches_a_line_current(results):
    r = results["none"]
    assert r.settled
    for dx, dy in ((15, 0), (25, 0), (0, 25), (-25, 0), (18, 18), (-15, -20)):
        distance = math.hypot(dx, dy) * .01
        exact = OMEGA * MU0 / 4 * CURRENT * hankel_size(OMEGA / C0 * distance)
        assert r.amplitude_v_m[50 + dy, 60 + dx] == pytest.approx(exact, rel=.1)
    assert hankel_size(2.0) == pytest.approx(math.hypot(.2238907791, .5103756726), rel=1e-6)


def test_closed_box_matches_the_sum_of_its_modes(results):
    r = results["closed"]
    a, b = .70, .68
    m, n = np.arange(1, 300)[:, None], np.arange(1, 300)[None, :]
    modes = (m * math.pi / a)**2 + (n * math.pi / b)**2
    k2 = OMEGA**2 * MU0 * EPS0 - 1j * OMEGA * MU0 * SMALL.absorption_s_m
    shape = lambda x, y: np.sin(m * math.pi * (x - 30) * .01 / a) * np.sin(n * math.pi * (y - 20) * .01 / b)
    for x, y in ((75, 50), (45, 35), (85, 70), (40, 75)):
        exact = OMEGA * MU0 * CURRENT * abs(np.sum(4 / (a * b) * shape(x, y) * shape(60, 50) / (k2 - modes)))
        assert r.amplitude_v_m[y, x] == pytest.approx(exact, rel=.08)


def test_walls_hold_and_only_the_gap_leaks(results):
    assert np.all(results["open"].amplitude_v_m[results["open"].metal] == 0)
    x0, x1, y0, y1 = SMALL.enclosure
    shut = results["closed"].amplitude_v_m.copy()
    shut[y0:y1 + 1, x0:x1 + 1] = 0
    assert np.all(shut == 0)
    leak = results["open"].amplitude_v_m
    assert leak[54, 103] > 5 * leak[54, 27]  # much stronger in front of the gap than behind the box


def test_wall_cells():
    opened, closed = walls(SMALL, "open"), walls(SMALL, "closed")
    assert closed.sum() == 2 * 71 + 2 * 67 and not walls(SMALL, "none").any()
    y, x = np.nonzero(closed & ~opened)
    assert set(x) == {100} and list(y) == list(range(51, 58)) and not (opened & ~closed).any()
    with pytest.raises(ValueError, match="box"):
        walls(SMALL, "ajar")
    region = outside(SMALL)
    assert region[54, 111] and not region[54, 110] and not region[54, 130] and not region[50, 60] and region[54, 129]


def test_shielding(results):
    db = shielding_db(results["none"], results["open"])
    x, y = SMALL.far_probe_xy
    assert db[y, x] == pytest.approx(20 * math.log10(results["none"].at("far") / results["open"].at("far")))
    wide = shielding_db(results["none"], simulate(replace(SMALL, gap_width_cells=21)))
    assert wide[y, x] < db[y, x] - 5


def test_result_does_not_depend_on_when_it_stops_or_on_the_source(results):
    longer = simulate(replace(SMALL, settle_tolerance=.0005))
    assert longer.steps > results["open"].steps and longer.at("far") == pytest.approx(results["open"].at("far"), rel=.05)
    double = simulate(replace(SMALL, source_current_a_m2=2e-3))
    assert double.amplitude_v_m == pytest.approx(2 * results["open"].amplitude_v_m, rel=1e-9)


def test_absorption_belongs_to_the_box(results):
    empty = replace(SMALL, absorption_s_m=0.0)
    assert np.array_equal(simulate(empty, "none").amplitude_v_m, results["none"].amplitude_v_m)
    assert simulate(replace(empty, max_steps=3000)).at("inside") != pytest.approx(results["open"].at("inside"), rel=.02)


def test_stopping_early_is_reported():
    r = simulate(replace(SMALL, max_steps=1200))
    assert not r.settled and r.steps == 1200 and r.last_change > .005
    with pytest.raises(ValueError, match="max_steps"):
        simulate(replace(SMALL, max_steps=300))


def test_history_shows_the_wave_arriving(results):
    r = results["open"]
    t = r.history_time_s
    assert t[0] == pytest.approx(7 * SMALL.dt_s) and np.diff(t) == pytest.approx(7 * SMALL.dt_s)
    for name, (x, y) in SMALL.probes.items():
        v = r.history_v_m[name]
        straight = math.hypot(x - 60, y - 50) * .01 / C0
        assert np.all(np.abs(v[t < .6 * straight]) < 1e-3 * np.abs(v).max())
        assert np.abs(v[-60:]).max() == pytest.approx(r.at(name), rel=.03)
    assert SMALL.probes == {"inside": (73, 50), "gap": (103, 54), "far": (125, 54)}


def test_step_and_settings():
    assert SMALL.dt_s == pytest.approx(.95 * .01 / (299792458 * math.sqrt(2))) and SMALL.cells_per_wavelength == pytest.approx(59.96, abs=.01)
    for item in fields(Config):
        value = getattr(SMALL, item.name)
        bad = (-1,) * len(value) if isinstance(value, tuple) else -1
        with pytest.raises(ValueError, match=item.name):
            replace(SMALL, **{item.name: bad})
    with pytest.raises(ValueError, match="dx_m"):
        replace(SMALL, dx_m=math.nan)
    for change, message in (({"courant_fraction": 1.01}, "courant"), ({"frequency_hz": 3e9}, "too coarse"), ({"enclosure": (30, 137, 20, 88)}, "enclosure"),
                            ({"gap_width_cells": 67}, "gap"), ({"source_xy": (10, 10)}, "source"), ({"far_probe_xy": (60, 50)}, "far probe"), ({"far_probe_xy": (139, 50)}, "far probe"),
                            ({"enclosure": (30, 100, 20)}, "4 values"), ({"nx": 140.5}, "nx"), ({"settle_tolerance": .6}, "settle"), ({"nx": 20}, "32")):
        with pytest.raises(ValueError, match=message):
            replace(SMALL, **change)


def test_study(tmp_path):
    rows = write_study(SMALL, tmp_path, gaps=(5, 21), frequencies=(4.5e8, 5e8))
    assert len(rows) == 4 and rows[2]["shielding_at_far_probe_db"] > rows[3]["shielding_at_far_probe_db"] and rows[3]["gap_width_m"] == pytest.approx(.21)
    assert len((tmp_path / "shielding_study.csv").read_text().splitlines()) == 5 and (tmp_path / "shielding_study.png").exists()


def test_command_line(tmp_path, results):
    from dataclasses import asdict
    (tmp_path / "small.json").write_text(json.dumps(asdict(SMALL)))
    command = [sys.executable, "-m", "fdtd", "--out", str(tmp_path / "out"), "--config"]
    subprocess.run([*command, str(tmp_path / "small.json")], check=True, capture_output=True)
    s = json.loads((tmp_path / "out/summary.json").read_text())
    db = shielding_db(results["none"], results["open"])
    assert s["settled"] and s["shielding_at_far_probe_db"] == pytest.approx(db[54, 125])
    assert s["shielding_outside_db"]["lowest"] == pytest.approx(db[outside(SMALL)].min()) and s["shielding_outside_db"]["median"] == pytest.approx(np.median(db[outside(SMALL)]))
    with (tmp_path / "out/probe_history.csv").open() as f:
        rows = list(csv.DictReader(f))
    assert float(rows[200]["inside_ez_v_per_m"]) == pytest.approx(results["open"].history_v_m["inside"][200], rel=1e-4)
    assert float(rows[200]["outside_gap_ez_v_per_m"]) == pytest.approx(results["open"].history_v_m["gap"][200], rel=1e-4)
    assert len((tmp_path / "out/near_field.csv").read_text().splitlines()) == 140 * 110 + 1 and (tmp_path / "out/near_field.png").exists()
    assert Config(**json.loads((ROOT / "examples/demo.json").read_text())) == Config()
    (tmp_path / "bad.json").write_text('{"nxx": 3}')
    r = subprocess.run([*command, str(tmp_path / "bad.json")], capture_output=True, text=True)
    assert r.returncode == 2 and "Traceback" not in r.stderr
