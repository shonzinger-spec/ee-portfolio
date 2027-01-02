import csv
import json
import math
import subprocess
import sys
from dataclasses import fields, replace
from pathlib import Path

import numpy as np
import pytest

from traction.model import Config, Segment, Train, cases, load, run, steel_charge, substation_shares, summarise

ROOT = Path(__file__).resolve().parents[1]
CFG = load(ROOT / "examples/demo.json")


def parked(x_km, current, **change):
    """One train standing still for ten seconds."""
    train = Train("t", x_km, 0.0, 0.0, (Segment(0, 10, current),))
    return replace(CFG, duration_s=10.0, dt_s=5.0, trains=(train,), **change)


def test_rail_against_the_exact_formula():
    # Steel and soil held at earth: each point current has an exact answer on a line with both ends open.
    c = parked(1.3, 900.0, length_km=4.0, substations_km=(.5, 3.5), nx=401, rail_ohm_per_km=.04, rail_insulation_ohm_km=.05, ground_rod_ohm=1e-9,
               rebar_ohm_per_km=1e-9, rebar_soil_ohm_km=1e-9, soil_remote_earth_ohm_m2=1e-6)
    a, z = math.sqrt(.04 / .05), math.sqrt(.04 * .05)
    def line(x, s):
        return z * math.cosh(a * min(x, s)) * math.cosh(a * (4 - max(x, s))) / math.sinh(a * 4)
    near = 900 * 2.2 / 3
    want = [900 * line(x, 1.3) - near * line(x, .5) - (900 - near) * line(x, 3.5) for x in run(c)["x_km"]]
    assert run(c)["rail_voltage_v"][0] == pytest.approx(want, rel=2e-4, abs=2e-3)


def test_small_network_built_by_hand():
    c = parked(.25, 100.0, length_km=1.0, substations_km=(0.0, 1.0), nx=3, soil_ny=3, soil_width_m=8.0, soil_effective_depth_m=2.0, soil_resistivity_ohm_m=50.0,
               soil_remote_earth_ohm_m2=4000.0, rail_ohm_per_km=.02, rail_insulation_ohm_km=5.0, rebar_ohm_per_km=.04, rebar_soil_ohm_km=.1, ground_rod_ohm=3.0)
    m = np.zeros((18, 18))
    def join(a, b, g):
        m[a, a] += g; m[b, b] += g; m[a, b] -= g; m[b, a] -= g
    length, width = (250, 500, 250), (2, 4, 2)  # metres belonging to each node; rail 0-2, steel 3-5 and 6-8, soil 9-17
    for i in range(3):
        for bar, side in ((3, 0), (6, 2)):
            join(i, bar + i, length[i] / 10000)
            join(bar + i, 9 + 3 * i + side, length[i] / 100)
            if i < 2:
                join(bar + i, bar + i + 1, 1 / .02)
        if i < 2:
            join(i, i + 1, 1 / .01)
        for j in range(3):
            node = 9 + 3 * i + j
            m[node, node] += length[i] * width[j] / 4000
            if i < 2:
                join(node, node + 3, 2 * width[j] / (50 * 500))
            if j < 2:
                join(node, node + 1, 2 * length[i] / (50 * 4))
    for bar in (3, 5, 6, 8):
        m[bar, bar] += 1 / 3
    v = np.linalg.solve(m, np.r_[50 - 75, 50, -25, np.zeros(15)])
    r = run(c)
    assert r["rail_voltage_v"][0] == pytest.approx(v[:3]) and r["rebar_voltage_v"][0].T.ravel() == pytest.approx(v[3:9], abs=1e-9)
    assert r["soil_potential_v"][0].ravel() == pytest.approx(v[9:], abs=1e-9)
    assert r["rail_leakage_a_per_m"][0] == pytest.approx([(v[i] - (v[3 + i] + v[6 + i]) / 2) / 5000 for i in range(3)])
    assert r["steel_to_soil_a_per_m"][0] == pytest.approx([(v[3 + i] - v[9 + 3 * i] + v[6 + i] - v[11 + 3 * i]) / 100 for i in range(3)], rel=1e-5, abs=1e-12)
    assert r["rod_current_a"][0] == pytest.approx([(v[3] + v[6]) / 3, (v[5] + v[8]) / 3], rel=1e-6)


def test_result_does_not_depend_on_the_grid():
    want = summarise(CFG, run(CFG))
    for nx, ny in ((41, 11), (161, 11), (81, 31), (100, 8)):
        c = replace(CFG, nx=nx, soil_ny=ny)
        got = summarise(c, run(c))
        for name in ("maximum_stray_current_a", "minimum_rail_potential_v", "largest_local_leakage_ma_per_m", "largest_ground_rod_current_ma"):
            assert got[name] == pytest.approx(want[name], rel=.01), name


def test_what_leaks_out_comes_back():
    for c in cases(CFG).values():
        r = run(c)
        assert r["substation_current_a"].sum(axis=1) == pytest.approx(r["train_current_a"].sum(axis=1))
        assert r["stray_current_a"] == pytest.approx(r["returning_current_a"], abs=1e-9) and r["earth_current_a"] == pytest.approx(0, abs=1e-9)
        k = int(r["stray_current_a"].argmax())
        ends = [int(round(x / .0125)) for x in c.substations_km]
        assert np.all(r["rail_leakage_a_per_m"][k][ends] < 0) and r["rail_leakage_a_per_m"][k].argmax() in range(20, 81)


def test_sharing_between_substations():
    assert substation_shares(.25, (0, 1)) == pytest.approx([.75, .25]) and substation_shares(.9, (0, .5, 1)) == pytest.approx([0, .2, .8])
    assert substation_shares(.1, (.3, .8)) == pytest.approx([1, 0]) and substation_shares(.9, (.3, .8)) == pytest.approx([0, 1]) and substation_shares(.4, (.7,)) == pytest.approx([1])


def test_moving_train():
    t = Train("a", .9, 10.0, 5.0, (Segment(0, 10, 100.0), Segment(10, 20, -50.0)))
    assert [t.position_km(s, 1.0) for s in (0, 5, 10, 30)] == pytest.approx([.9, .9, .95, 1.0]) and replace(t, speed_m_s=-100).position_km(30, 1.0) == 0
    assert [t.current_a(s) for s in (4, 5, 14.9, 15, 25)] == [0, 100, 100, -50, 0]
    between = run(parked(.50625, 900.0))["rail_voltage_v"][0]  # halfway between two nodes
    assert between == pytest.approx((run(parked(.5, 900.0))["rail_voltage_v"][0] + run(parked(.5125, 900.0))["rail_voltage_v"][0]) / 2)


def test_demo_numbers():
    s = {name: summarise(c, run(c)) for name, c in cases(CFG).items()}
    base = s["as built"]
    assert base["maximum_stray_current_a"] == pytest.approx(.103, abs=.001) and base["time_of_maximum_s"] == 30
    assert s["insulation ten times worse"]["maximum_stray_current_a"] == pytest.approx(10 * base["maximum_stray_current_a"], rel=.03)
    assert s["last substation off"]["maximum_stray_current_a"] > 3 * base["maximum_stray_current_a"]
    assert base["average_leakage_at_maximum_ma_per_m"] == pytest.approx(.103, abs=.001)
    two_km = replace(CFG, length_km=2.0, substations_km=(0.0, 2.0))
    r = run(two_km)
    assert summarise(two_km, r)["average_leakage_at_maximum_ma_per_m"] == pytest.approx(1000 * r["stray_current_a"].max() / 2000)


def test_steel_charge():
    r = {"time_s": np.array([0.0, 2.0, 4.0]), "steel_to_soil_a_per_m": np.array([[1.0, -1.0], [3.0, 1.0], [1.0, -1.0]])}
    assert steel_charge(r) == pytest.approx([8, 2])


def test_bad_input_is_refused():
    for f in fields(Config):
        if f.name not in ("trains", "substations_km"):
            for bad in (0, math.nan, -1.0):
                with pytest.raises(ValueError, match=f.name):
                    replace(CFG, **{f.name: bad}).validate()
    for change in ({"nx": 41.0}, {"dt_s": 7.0}, {"substations_km": (0.0, 0.0, 1.0)}, {"substations_km": ()}, {"substations_km": (0.0, 1.1)}, {"trains": ()}, {"trains": CFG.trains[:1] * 2}):
        with pytest.raises(ValueError):
            replace(CFG, **change).validate()
    t = CFG.trains[0]
    gap = (Segment(0, 50, 1.0), Segment(60, 120, 1.0))
    for change in ({"initial_km": 1.2}, {"speed_m_s": math.nan}, {"start_s": 130.0}, {"schedule": ()}, {"schedule": gap}, {"schedule": (Segment(0, 100, 1.0),)}, {"schedule": (Segment(0, 120, math.inf),)}):
        with pytest.raises(ValueError, match="train"):
            run(replace(CFG, trains=(replace(t, **change),)))


def test_command_line(tmp_path):
    command = [sys.executable, "-m", "traction", "--out", str(tmp_path), "--config"]
    subprocess.run([*command, str(ROOT / "examples/demo.json")], check=True, capture_output=True)
    s = json.loads((tmp_path / "summary.json").read_text())
    assert s["as built"]["maximum_stray_current_a"] < .11 and len(s) == 5
    with (tmp_path / "track_profile.csv").open() as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 25 * 81 and float(rows[81 * 6 + 40]["rail_leakage_a_per_m"]) == pytest.approx(run(CFG)["rail_leakage_a_per_m"][6, 40], rel=1e-6)
    assert (tmp_path / "stray_current.png").read_bytes().startswith(b"\x89PNG") and (tmp_path / "train_profile.csv").exists()
    (tmp_path / "bad.json").write_text('{"substations_km": [0], "trains": [], "dt": 1}')
    r = subprocess.run([*command, str(tmp_path / "bad.json")], capture_output=True, text=True)
    assert r.returncode == 2 and "Traceback" not in r.stderr
