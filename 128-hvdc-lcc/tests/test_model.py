import csv
import json
import math
import subprocess
import sys
from dataclasses import fields, replace
from pathlib import Path

import numpy as np
import pytest

from hvdc_lcc.model import LinkConfig, Scenario, firing_schedule, load_scenario, operating_point, sequence_shares, simulate

ROOT = Path(__file__).resolve().parents[1]
BASE = LinkConfig()


def run(degrees, end=2.5, **change):
    cfg = replace(BASE, **change)
    return simulate(Scenario("test", degrees, 1.0, cfg, end))


def test_sequence_voltages():
    assert sequence_shares(0.0) == pytest.approx((1.0, 0.0), abs=1e-12)
    for d in (20.0, 30.0, 60.0):
        c = math.cos(math.radians(d))
        positive, negative = sequence_shares(d)
        # By hand: with B and C at -/+(120 - d), V1 = (1 + 2 cos d) / 3 and V2 = (1 + 2 cos(120 + d)) / 3 in size, one way round.
        assert positive == pytest.approx((1 + 2 * c) / 3)
        assert negative == pytest.approx(abs(1 + 2 * math.cos(math.radians(240 - d))) / 3)


def bridge_waveform(degrees, alpha_deg):
    """Output of one ideal six-pulse bridge fired at equal intervals, from the phase voltages."""
    angle = np.linspace(0, 2 * np.pi, 72001)[:-1]
    out = np.zeros_like(angle)
    for k, shift in enumerate(np.deg2rad([0.0, -120.0 + degrees, 120.0 - degrees])):
        phase = math.sqrt(2 / 3) * 200 * np.sin(angle + shift)
        x = (angle - math.radians(alpha_deg + 30 + 120 * k)) % (2 * np.pi)
        out += phase * ((x < 2 * np.pi / 3) * 1.0 - ((x >= np.pi) & (x < 5 * np.pi / 3)))
    return angle, out


def test_dc_voltage_and_ripple_match_a_bridge_waveform():
    for degrees, alpha in ((0.0, 20.0), (20.0, 15.0), (30.0, 5.0)):
        angle, wave = bridge_waveform(degrees, alpha)
        positive, negative = sequence_shares(degrees)
        assert 2 * wave.mean() == pytest.approx(BASE.no_load_kv(positive) * math.cos(math.radians(alpha)), rel=1e-3)
        second = 2 * abs(np.mean(wave * np.exp(-2j * angle)))
        assert 2 * second == pytest.approx(BASE.no_load_kv(negative), abs=0.5)
    r = run(20.0)
    assert r["ripple_voltage_during_kv"] == pytest.approx(BASE.no_load_kv(sequence_shares(20.0)[1]))
    assert r["ripple_current_during_ka"] == pytest.approx(r["ripple_voltage_during_kv"] / (2 * 2 * math.pi * 60 * 0.5))


def test_starting_point_balances_the_link():
    current, alpha, voltage = operating_point(BASE)
    assert voltage * current == pytest.approx(1800)
    no_load, drop = 2 * 3 * math.sqrt(2) / math.pi * 200, 2 * 3 / math.pi * 6
    assert voltage == pytest.approx(no_load * math.cos(alpha) - drop * current)
    assert voltage - 2 * current == pytest.approx(no_load * math.cos(math.radians(20)) - drop * current)
    r = run(0.0)
    assert np.ptp(r["power_mw"]) < 1e-6 and r["settling_after_start_s"] == 0


def test_moderate_disturbance_is_ridden_through():
    r = simulate(load_scenario(ROOT / "examples/phase_imbalance.json"))
    assert r["power_during_mw"] == pytest.approx(1800, rel=.002) and not r["receiving_end_controls_current"]
    assert 1500 < r["power_lowest_mw"] < 1700 and r["alpha_min_deg"] > 5
    assert r["power_at_end_mw"] == pytest.approx(1800, rel=1e-4)
    assert 0.1 < r["settling_after_start_s"] < .4 and 0.05 < r["settling_after_end_s"] < .4
    assert r["max_negative_sequence_pct"] == pytest.approx(18.479, abs=.001)


def test_strong_disturbance_hands_current_control_to_the_receiving_end():
    r = simulate(load_scenario(ROOT / "examples/strong_imbalance.json"))
    assert r["receiving_end_controls_current"] and r["alpha_min_deg"] == pytest.approx(5, abs=.01)
    k = np.searchsorted(r["time_s"], 2.4)
    i, no_load, drop = r["current_ka"][k], BASE.no_load_kv(), 2 * 3 / math.pi * 6
    vr = no_load * sequence_shares(30.0)[0] * math.cos(math.radians(5)) - drop * i
    # Settled by hand: voltage at its limit, current one margin below the order, and the order is power over voltage.
    assert r["rectifier_vdc_kv"][k] == pytest.approx(vr, rel=1e-5) and i == pytest.approx(.9 * 1800 / vr, rel=1e-4)
    assert no_load * math.cos(math.radians(r["gamma_deg"][k])) - drop * i == pytest.approx(vr - 2 * i, rel=1e-4)
    assert r["power_during_mw"] == pytest.approx(1620, rel=1e-3)
    assert r["power_at_end_mw"] == pytest.approx(1800, rel=1e-4) and r["gamma_deg"][-1] == pytest.approx(20)
    assert r["received_during_mw"] == pytest.approx(r["power_during_mw"] - 2 * i**2, rel=1e-3)


def test_without_an_end_the_disturbance_stays():
    r = run(30.0, end=None)
    assert r["settling_after_end_s"] is None and r["power_at_end_mw"] == pytest.approx(1620, rel=1e-3)
    assert r["phase_angle_disturbance_deg"][-1] == 30 and r["disturbance_deg"] == 30


def test_current_limits():
    r = run(30.0, max_current_ka=3.9)
    k = np.searchsorted(r["time_s"], 2.4)
    assert r["current_order_ka"][k] == pytest.approx(3.9) and r["current_ka"][k] == pytest.approx(.9 * 3.9, rel=1e-4)
    deep = run(60.0)
    k = np.searchsorted(deep["time_s"], 2.4)
    v, normal = deep["rectifier_vdc_kv"][k], operating_point(BASE)[2]
    assert v < .7 * normal
    assert deep["current_order_ka"][k] == pytest.approx(4.3 * v / (.7 * normal), rel=1e-4)
    plain = run(60.0, low_voltage_limit=0.0)
    assert plain["current_order_ka"][k] == pytest.approx(4.3)


def test_line_current_follows_its_equation():
    r = run(30.0)
    h = BASE.dt_s
    slope = np.diff(r["current_ka"]) / h
    expected = (r["rectifier_vdc_kv"] - r["inverter_vdc_kv"] - 2 * r["current_ka"])[:-1] / .5
    assert slope == pytest.approx(expected, abs=1e-6)
    assert r["power_mw"] == pytest.approx(r["rectifier_vdc_kv"] * r["current_ka"])


def test_smaller_steps_change_little():
    a, b = run(30.0), run(30.0, dt_s=.00005)
    for key in ("power_lowest_mw", "max_dc_current_ka", "power_during_mw", "gamma_max_deg"):
        assert a[key] == pytest.approx(b[key], rel=.01)


def test_controller_recovers_quickly_after_being_held_at_its_limit():
    short, long = run(50.0, end=1.5), run(50.0, end=3.0)
    assert long["settling_after_end_s"] == pytest.approx(short["settling_after_end_s"], abs=.01)


def test_twelve_pulses_per_cycle():
    events = firing_schedule(15.0, 60.0, cycles=2)
    assert len(events) == 24 and [e["electrical_deg"] for e in events[:3]] == [15, 45, 75]
    assert [e["valve"] for e in events[:12:2]] == [1, 2, 3, 4, 5, 6] and {e["bridge"] for e in events[1::2]} == {"bridge_b"}
    assert np.diff([e["time_s"] for e in events]) == pytest.approx(1 / 720) and events[0]["time_s"] == pytest.approx(15 / 360 / 60)
    assert [e["cycle"] for e in events] == [0] * 12 + [1] * 12


def test_bad_settings_are_refused():
    for item in fields(LinkConfig):
        for bad in (math.nan, -1.0):
            with pytest.raises(ValueError, match=item.name):
                replace(BASE, **{item.name: bad})
    for change, message in (({"target_power_mw": 2100.0}, "within its limits"), ({"target_power_mw": 9000.0}, "cannot carry"),
                            ({"dt_s": .01}, "dt_s"), ({"rectifier_alpha_min_deg": 85.0}, "angle limits"), ({"current_margin": .6}, "current_margin"),
                            ({"transformer_secondary_ratio": 1.2}, "ratio"), ({"rectifier_alpha_max_deg": 10.0}, "lower its voltage")):
        with pytest.raises(ValueError, match=message):
            replace(BASE, **change)
    for args in ((-1.0, 1.0, 2.0), (61.0, 1.0, 2.0), (math.nan, 1.0, 2.0), (10.0, 0.0, 2.0), (10.0, 2.0, 1.0), (10.0, 1.0, 9.0)):
        with pytest.raises(ValueError, match="disturbance"):
            Scenario("x", args[0], args[1], BASE, args[2])
    with pytest.raises(ValueError):
        firing_schedule(0, 60)


def test_command_line(tmp_path):
    command = [sys.executable, "-m", "hvdc_lcc", "--output", str(tmp_path), "--scenario"]
    subprocess.run([*command, str(ROOT / "examples/strong_imbalance.json")], check=True, capture_output=True)
    summary = json.loads((tmp_path / "summary.json").read_text())
    assert summary["power_during_mw"] == pytest.approx(1620, rel=1e-3) and len(summary["firing_schedule_first_two_cycles"]) == 24
    with (tmp_path / "link_trace.csv").open() as f:
        rows = list(csv.DictReader(f))
    assert float(rows[-1]["time_s"]) == 4 and float(rows[0]["power_mw"]) == pytest.approx(1800)
    assert (tmp_path / "control_plot.png").read_bytes().startswith(b"\x89PNG")
    bad = tmp_path / "bad.json"
    bad.write_text('{"name": "x", "phase_angle_disturbance_deg": 10, "disturbance_start_s": 1, "lnk": {}}')
    r = subprocess.run([*command, str(bad)], capture_output=True, text=True)
    assert r.returncode == 2 and "lnk" in r.stderr and "Traceback" not in r.stderr
