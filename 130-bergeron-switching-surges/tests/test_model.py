import cmath
import csv
import json
import math
import subprocess
import sys
from dataclasses import fields, replace
from pathlib import Path

import numpy as np
import pytest

from bergeron.model import LineConfig, Scenario, closing_study, load_scenario, reflection, simulate, zero_crossing_delays

ROOT = Path(__file__).resolve().parents[1]
CREST = load_scenario(ROOT / "examples/close_at_90deg.json")
PEAK = 500 * math.sqrt(2 / 3)


def run(angle=90.0, **change):
    return simulate(Scenario("test", angle, replace(CREST.config, **change)))


def test_reflection():
    assert reflection(None, 300) == 1 and reflection(300, 300) == 0
    assert reflection(20, 300) == pytest.approx(-.875) and reflection(900, 300) == pytest.approx(.5)
    for bad in ((0, 300), (20, 0), (-1, 300)):
        with pytest.raises(ValueError):
            reflection(*bad)


@pytest.mark.parametrize("load", [None, 900.0, 300.0, 50.0])
@pytest.mark.parametrize("angle", [0.0, 70.0, 200.0])
def test_far_end_matches_the_sum_of_all_echoes(load, angle):
    """Lattice diagram: echo m arrives after 2m+1 travel times, each round trip multiplied by both reflections."""
    r = run(angle, load_resistance_ohm=load, duration_s=.03)
    source, far = reflection(20, 300), 1.0 if load is None else (load - 300) / (load + 300)
    for phase, shift in enumerate((0, -120, 120)):
        expected = np.zeros(len(r["time_s"]))
        for m in range(40):
            since = r["time_s"] - .005 - (2 * m + 1) * .001
            e = PEAK * np.sin(2 * math.pi * 60 * since + math.radians(angle + shift))
            expected += np.where(since > -1e-9, (1 + far) * 300 / 320 * (source * far)**m * e, 0)
        assert r["load_voltage_kv"][:, phase] == pytest.approx(expected, abs=1e-6)
        current = r["load_current_ka"][:, phase]
        assert current == pytest.approx(0 * current if load is None else expected / load, abs=1e-9)


def test_long_run_matches_the_phasor_solution():
    for load in (None, 400.0):
        r = run(load_resistance_ohm=load, duration_s=2.0)
        beta = 2 * math.pi * 60 * .001
        y = 0 if load is None else 1 / load
        sending_v = cmath.cos(beta) + 300j * cmath.sin(beta) * y  # per unit of far-end voltage
        sending_i = 1j * cmath.sin(beta) / 300 + cmath.cos(beta) * y
        last = slice(-1000, None)
        assert np.max(r["load_voltage_kv"][last, 0]) == pytest.approx(PEAK / abs(sending_v + 20 * sending_i), rel=1e-3)
        assert np.max(r["source_current_ka"][last, 0]) == pytest.approx(PEAK * abs(sending_i) / abs(sending_v + 20 * sending_i), rel=1e-3)
        phase = cmath.phase(1 / (sending_v + 20 * sending_i))
        k = np.arange(len(r["time_s"]))[last]
        angle = 2 * math.pi * 60 * (r["time_s"][k] - .005) + math.pi / 2
        assert r["load_voltage_kv"][k, 0] == pytest.approx(PEAK / abs(sending_v + 20 * sending_i) * np.sin(angle + phase), abs=.5)


def test_source_end_obeys_ohms_law():
    r = run(30.0, insertion_resistance_ohm=400.0, insertion_time_s=.01, pole_delay_s=(0, .002, .004))
    for phase, delay in enumerate((0, .002, .004)):
        first, later = round((.005 + delay) / 5e-5), round((.015 + delay) / 5e-5)
        drop = r["source_emf_kv"][:, phase] - r["sending_voltage_kv"][:, phase]
        i = r["source_current_ka"][:, phase]
        assert np.all(i[:first] == 0) and not r["breaker_closed"][first - 1, phase] and r["breaker_closed"][first, phase]
        assert drop[first:later] == pytest.approx(420 * i[first:later], abs=1e-9)
        assert drop[later:] == pytest.approx(20 * i[later:], abs=1e-9)
        assert np.all(r["load_voltage_kv"][:first + 20, phase] == 0) and r["load_voltage_kv"][first + 20, phase] != 0


def test_first_arrival_and_summary():
    r = run()
    assert r["first_arrival_time_s"] == pytest.approx(.006) and r["first_arrival_phase_a_kv"] == pytest.approx(2 * PEAK * 300 / 320)
    assert r["peak_per_unit"] == pytest.approx(1.875) and r["peak_phase_to_ground_kv"] == pytest.approx(1.875 * PEAK)
    v = r["load_voltage_kv"]
    assert r["peak_by_phase_per_unit"] == pytest.approx(np.abs(v).max(0) / PEAK) and r["peak_per_unit"] == max(r["peak_by_phase_per_unit"])
    pairs = np.abs([v[:, 0] - v[:, 1], v[:, 1] - v[:, 2], v[:, 2] - v[:, 0]]).max()
    assert r["peak_line_to_line_kv"] == pytest.approx(pairs) and r["peak_line_to_line_per_unit"] == pytest.approx(pairs / 500 / math.sqrt(2))
    assert run(0.0)["peak_by_phase_per_unit"][0] < 1.3
    assert run(0.0, pole_delay_s=(0, .001, .002))["first_arrival_time_s"] == pytest.approx(.006)


def test_matched_insertion_resistor_absorbs_the_first_echo():
    r = run(insertion_resistance_ohm=280.0, insertion_time_s=.02)
    k = round((.005 + .003) / 5e-5)  # second arrival: no echo, so the far end just follows the source
    assert r["load_voltage_kv"][k, 0] == pytest.approx(PEAK * math.cos(2 * math.pi * 60 * .002))


def test_ways_to_limit_the_surge():
    rows = closing_study(CREST, step_deg=15.0)
    assert len(rows) == 12 and all(1.85 < row["highest"] <= 1.8751 for row in rows)
    assert min(row["phase_a"] for row in rows) < 1.3
    assert all(1.3 < row["highest_with_insertion_resistor"] < 1.45 for row in rows)
    assert rows[0]["highest_closing_phases_in_turn"] == pytest.approx(rows[0]["phase_a"], abs=.01)
    assert rows[6]["highest_closing_phases_in_turn"] > 1.8
    delays = zero_crossing_delays(CREST.config)
    for delay, shift in zip(delays, (0, -120, 120)):
        assert abs(math.sin(2 * math.pi * 60 * delay + math.radians(shift))) < .011  # half a time step
    assert rows[0]["highest_with_insertion_resistor"] == pytest.approx(
        run(0.0, insertion_resistance_ohm=300.0, insertion_time_s=.01)["peak_per_unit"])


def test_bad_settings_are_refused():
    cfg = CREST.config
    for item in fields(LineConfig):
        for bad in (math.nan, -1.0):
            value = (0.0, bad, 0.0) if item.name == "pole_delay_s" else bad
            with pytest.raises(ValueError, match=item.name):
                replace(cfg, **{item.name: value})
    for change, message in (({"propagation_speed_km_s": 299000.0}, "travel time"), ({"close_time_s": .005025}, "close_time_s"),
                            ({"insertion_time_s": .00001}, "insertion_time_s"), ({"pole_delay_s": (0, 0, .00001)}, "pole_delay_s"),
                            ({"pole_delay_s": (0, 0)}, "three"), ({"duration_s": .0055}, "before the first wave"), ({"length_km": 1e-6}, "travel time"),
                            ({"load_resistance_ohm": 0.0}, "load_resistance_ohm")):
        with pytest.raises(ValueError, match=message):
            replace(cfg, **change)
    for angle in (-1.0, 360.0, math.nan):
        with pytest.raises(ValueError, match="closing angle"):
            Scenario("x", angle, cfg)


def test_command_line(tmp_path):
    example = ROOT / "examples/close_at_0deg.json"
    command = [sys.executable, "-m", "bergeron", "--output", str(tmp_path), "--scenario"]
    subprocess.run([*command, str(example)], check=True, capture_output=True)
    with (tmp_path / "wave_trace.csv").open() as f:
        rows = list(csv.DictReader(f))
    r = run(0.0)
    assert len(rows) == 1201 and float(rows[500]["remote_v_b_kv"]) == pytest.approx(r["load_voltage_kv"][500, 1], rel=1e-6)
    assert float(rows[500]["remote_v_ca_kv"]) == pytest.approx(r["load_voltage_kv"][500, 2] - r["load_voltage_kv"][500, 0], rel=1e-6)
    assert json.loads((tmp_path / "summary.json").read_text())["peak_per_unit"] == pytest.approx(r["peak_per_unit"])
    study = json.loads(subprocess.run([*command, str(example), "--study"], check=True, capture_output=True, text=True).stdout)
    assert study["highest_closing_phases_in_turn"]["lowest"] < 1.3 and len((tmp_path / "closing_angles.csv").read_text().splitlines()) == 37
    for name in ("surge_plot.png", "closing_angles.png"):
        assert (tmp_path / name).read_bytes().startswith(b"\x89PNG")
    data = json.loads(example.read_text())
    data["line"]["duration_s"] = .0055
    (tmp_path / "bad.json").write_text(json.dumps(data))
    bad = subprocess.run([*command, str(tmp_path / "bad.json")], capture_output=True, text=True)
    assert bad.returncode == 2 and "before the first wave" in bad.stderr and "Traceback" not in bad.stderr
