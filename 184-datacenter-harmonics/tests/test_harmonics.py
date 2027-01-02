import csv
import json
import math
import subprocess
import sys
from dataclasses import fields, replace
from pathlib import Path

import numpy as np
import pytest

from harmonics import Scenario, analyze, compare, current_limits, describe, impedance, load, rack_currents, resonance_order, source_impedance, spectrum

ROOT = Path(__file__).resolve().parents[1]
S = Scenario()
EVEN = replace(S, rack_count=3, rack_load_min_kw=100.0, rack_load_max_kw=100.0, timing_spread_rad=0.0, cycles=2)


def test_spectrum_of_a_known_wave():
    t = np.arange(10 * 256) / 256
    x = spectrum(3 + math.sqrt(2) * (12 * np.cos(2 * np.pi * t) + 2 * np.cos(2 * np.pi * 5 * t + .7)), 256)
    assert x[1] == pytest.approx(12) and x[5] == pytest.approx(2 * np.exp(.7j)) and np.abs(np.delete(x, [0, 1, 5])).max() < 1e-12
    for bad in ((np.zeros(300), 256), (np.zeros(200), 100)):
        with pytest.raises(ValueError, match="whole cycles"):
            spectrum(*bad)


def test_rack_current_by_hand():
    loads, i = rack_currents(EVEN)
    size = 100e3 / (math.sqrt(3) * 480 * .99)
    assert list(loads) == [100] * 3 and np.abs(i[:, :, 1]) == pytest.approx(size) and np.abs(i[:, :, 5]) == pytest.approx(.04 * size)
    power = math.sqrt(3) * 480 * np.exp(-1j * np.pi / 2) * np.conj(i[0, 0, 1])  # phase A of the supply is a sine
    assert power.real == pytest.approx(100e3) and power.imag == pytest.approx(100e3 * math.tan(math.acos(.99)))


def test_time_shift_cancels_high_orders_most():
    spread = replace(S, rack_count=400, timing_spread_rad=.08, cycles=1, samples_per_cycle=128)
    share = analyze(spread)["remaining_share"]
    for order in (1, 5, 11, 19):
        assert share[order] == pytest.approx(math.exp(-(order * .08) ** 2 / 2), abs=.05)
    _, i = rack_currents(replace(S, rack_count=2))
    late = np.angle(i[0, :, 1] * np.exp(1j * np.pi / 2))
    assert np.exp(1j * np.angle(i[0, :, 7] * np.exp(1j * np.pi / 2))) == pytest.approx(np.exp(7j * late))


def test_sum_of_three_phases():
    r = analyze(EVEN)
    neutral, one = np.abs(r["neutral_current_a"]), np.abs(r["load_current_a"][0])
    assert neutral[[3, 9]] == pytest.approx(3 * one[[3, 9]]) and neutral[[1, 5, 7, 11]] == pytest.approx(0, abs=1e-9)
    assert describe(EVEN, r)["neutral_current_a"] == pytest.approx(3 * math.hypot(one[3], one[9]))


def test_circuit_by_hand():
    s = replace(EVEN, source_voltage_harmonics_pct=(), capacitor_kvar=100.0, short_circuit_mva=10.0, source_x_over_r=3.0)
    r = analyze(s)
    size = 480**2 / 10e6
    assert source_impedance(s) == pytest.approx((size / math.sqrt(10), 3 * size / math.sqrt(10))) and impedance((2.0, 3.0))[4] == pytest.approx(4 + 12j)
    i = r["load_current_a"][0]
    for h in (1, 3, 7, 11):
        z, c = complex(size / math.sqrt(10) * math.sqrt(h), 3 * h * size / math.sqrt(10)), -1j * 480**2 / 100e3 / h
        both = z * c / (z + c)
        want = -i[h] * both + (480 / math.sqrt(3) * -1j * c / (z + c) if h == 1 else 0)
        v = r["voltage_v"]["connection point"][0, h]
        assert v == pytest.approx(want) and r["grid_current_a"][0, h] == pytest.approx(i[h] + v / c)
    assert r["demand_current_a"] == pytest.approx(np.abs(r["grid_current_a"][:, 1]).max()) and r["short_circuit_current_a"] == pytest.approx(10e6 / math.sqrt(3) / 480)
    assert 480 / math.sqrt(3) / abs(complex(*source_impedance(s))) == pytest.approx(r["short_circuit_current_a"])  # one supply, one strength


def test_voltage_drops_towards_the_racks():
    r = analyze(EVEN)
    v, rack = r["voltage_v"], r["load_current_a"] / 3
    for h in (1, 5, 11):
        def z(pair):
            return pair[0] * math.sqrt(h) + 1j * h * pair[1]
        below = v["connection point"][:, h] - 3 * rack[:, h] * z(EVEN.transformer_ohm)
        assert v["transformer"][:, h] == pytest.approx(below)
        for pair, name in ((EVEN.distribution_ohm, "distribution 2"), (EVEN.busway_ohm, "busway 2"), (EVEN.rack_cable_ohm, "rack 2")):
            below = below - rack[:, h] * z(pair)
            assert v[name][:, h] == pytest.approx(below)
    full = analyze(S)["voltage_v"]
    _, i = rack_currents(S)
    assert full["distribution 1"][:, 5] - full["busway 1"][:, 5] == pytest.approx(i[:, 0::3, 5].sum(axis=1) * (.0008 * math.sqrt(5) + 5j * .0012))
    assert full["busway 2"][:, 5] - full["rack 5"][:, 5] == pytest.approx(i[:, 4, 5] * (.002 * math.sqrt(5) + 5j * .002))


def test_source_distortion_passes_through_without_load():
    s = replace(EVEN, current_harmonics=(), capacitor_kvar=0.0, source_voltage_harmonics_pct=((5, 2.0),))
    v = np.abs(analyze(s)["voltage_v"]["connection point"][:, 5])
    assert v == pytest.approx(.02 * 480 / math.sqrt(3))


def test_resonance():
    assert resonance_order(S) == pytest.approx(math.sqrt(20e6 / 165e3 * math.hypot(1, 5) / 5)) == pytest.approx(11.12, abs=.01) and resonance_order(replace(S, capacitor_kvar=0.0)) is None
    (_, without), (_, with_cap) = compare(S).values()
    point = [r["voltage_pct"]["connection point"][0] for r in (without, with_cap)]
    assert int(np.argmax(point[1] / np.maximum(point[0], 1e-9))) == 11 and point[1][11] > 12 * point[0][11]
    assert without["largest_current_order"] == 3 and without["largest_voltage_order"] == 5 and with_cap["largest_voltage_order"] == 11
    assert np.abs(with_cap["load_current_a"]) == pytest.approx(np.abs(without["load_current_a"])) and without["voltage_ok"] and not with_cap["voltage_ok"]


def test_limits():
    for ratio, total, first in ((19.9, 5, 4), (20, 8, 7), (50, 12, 10), (100, 15, 12), (1000, 20, 15)):
        each, got = current_limits(ratio)
        assert got == total and each[3] == first and each[6] == first / 2 and each[8] == first
    assert current_limits(10)[0][[10, 11, 16, 17, 22, 23, 34, 35, 50]] == pytest.approx([4, 2, 2, 1.5, 1.5, .6, .6, .3, .3])
    with pytest.raises(ValueError, match="ratio"):
        current_limits(0)


def test_verdicts():
    strong = replace(EVEN, short_circuit_mva=200.0, capacitor_kvar=0.0, source_voltage_harmonics_pct=())
    assert analyze(strong)["current_ok"] and analyze(strong)["voltage_ok"]
    assert not analyze(replace(strong, current_harmonics=((35, .02),)))["current_ok"]  # one order too large
    many = analyze(replace(strong, short_circuit_mva=6.0, current_harmonics=tuple((h, .035) for h in (3, 5, 7))))
    assert many["current_pct"][0, 3] < 4 and many["current_total_pct"][0] == pytest.approx(math.sqrt(3) * many["current_pct"][0, 3], rel=.02) and not many["current_ok"]
    assert not analyze(replace(strong, source_voltage_harmonics_pct=((7, 6.0),)))["voltage_ok"]
    total = analyze(replace(strong, source_voltage_harmonics_pct=((5, 4.8), (7, 4.8), (11, 4.8))))
    assert total["voltage_total_pct"]["connection point"].max() > 8 and not total["voltage_ok"]


def test_bad_input_is_refused():
    plain = [f.name for f in fields(Scenario) if not f.name.endswith(("_ohm", "harmonics", "_pct"))]
    for name in plain:
        for bad in (math.nan, -1, True):
            with pytest.raises(ValueError, match=name):
                replace(S, **{name: bad})
    for change in ({"rack_count": 2.5}, {"seed": 1.5}, {"samples_per_cycle": 100}, {"rack_load_max_kw": 50.0}, {"power_factor": 1.1}, {"transformer_ohm": (1.0,)}, {"busway_ohm": (-1.0, 0)},
                   {"current_harmonics": ((51, .1),)}, {"current_harmonics": ((5, .1), (5, .2))}, {"source_voltage_harmonics_pct": ((1, .1),)}, {"source_voltage_harmonics_pct": ((5, math.nan),)}):
        with pytest.raises(ValueError):
            replace(S, **change)


def test_command_line(tmp_path):
    assert load(ROOT / "examples/demo.json") == S
    command = [sys.executable, str(ROOT / "harmonics.py"), "--out", str(tmp_path)]
    subprocess.run(command, check=True, capture_output=True)
    summary, r = json.loads((tmp_path / "summary.json").read_text())["cases"], analyze(S)
    assert summary["with capacitor"]["largest_voltage_pct"] == pytest.approx(23.24, abs=.01) and summary["without capacitor"]["voltage_within_limits"] is True
    with (tmp_path / "harmonics.csv").open() as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 2 * 3 * 49
    row = next(x for x in rows if (x["case"], x["phase"], x["order"]) == ("with capacitor", "B", "11"))
    assert float(row["voltage_pct"]) == pytest.approx(r["voltage_pct"]["connection point"][1, 11], rel=1e-4) and float(row["current_limit_pct"]) == 2
    assert (tmp_path / "pcc_harmonics.png").read_bytes().startswith(b"\x89PNG")
    (tmp_path / "bad.json").write_text('{"racks": 3}')
    run = subprocess.run([*command, "--config", str(tmp_path / "bad.json")], capture_output=True, text=True)
    assert run.returncode == 2 and "Traceback" not in run.stderr
