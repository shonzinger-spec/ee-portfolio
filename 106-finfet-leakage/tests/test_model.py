import csv
import json
import math
import subprocess
import sys
from dataclasses import fields, replace

import numpy as np
import pytest
from scipy.integrate import quad

from finfet_leakage.model import (HBAR, KB, M0, PATHS, Q, FinFET, _modes, barrier_profile, channel_currents, gate_current,
                                  leakage_components, sweep, swing_mv_per_decade, wkb_transmission)

BASE = FinFET()


def at(length=7.0, temp=300.0, **change):
    return leakage_components(replace(BASE, channel_length_nm=length, temperature_k=temp, **change))


def test_barrier_matches_its_equation_and_its_ends():
    d = replace(BASE, channel_length_nm=9.0, gate_voltage_v=0.1)
    x, u = barrier_profile(d)
    assert u[0] == pytest.approx(-0.10) and u[-1] == pytest.approx(-0.10 - 0.7)
    # The potential relaxes to the gate's value over the natural length: u'' = (u - top) / length**2.
    h = x[1] - x[0]
    bend = (u[2:] - 2 * u[1:-1] + u[:-2]) / h**2
    assert bend == pytest.approx((u[1:-1] - 0.45) / (d.natural_length_nm * 1e-9)**2, rel=1e-3, abs=1e13)
    assert replace(BASE, channel_length_nm=20.0).natural_length_nm == pytest.approx(
        math.sqrt(11.7 / (2 * 20) * (1 + 20 * 4 / (4 * 11.7 * 1.3)) * 4 * 1.3))
    assert barrier_profile(replace(BASE, channel_length_nm=20.0))[1].max() == pytest.approx(0.55, abs=0.01)


def test_tunneling_against_exact_formulas():
    x = np.linspace(0, 5e-9, 4001)
    k = math.sqrt(2 * 0.2 * M0 * Q) / HBAR
    flat = wkb_transmission(np.full_like(x, 0.4), x, [0.1, 0.4, 0.9], 0.2)
    assert flat == pytest.approx([math.exp(-2 * k * math.sqrt(0.3) * 5e-9), 1, 1])
    ramp = wkb_transmission(0.5 * (1 - x / x[-1]), x, 0.0, 0.2)[0]
    assert ramp == pytest.approx(math.exp(-4 / 3 * k * math.sqrt(0.5) * 5e-9), rel=1e-4)


def test_filled_states_match_direct_integration():
    for energy in (-0.1, 0.0, 0.3):
        for temp in (250.0, 400.0):
            f = lambda q: 1 / (1 + math.exp(min(700, (energy * Q + (HBAR * q)**2 / (2 * 0.2 * M0)) / (KB * temp))))
            direct = quad(f, -3e9, 3e9, limit=400, points=[0])[0] / (2 * math.pi)
            assert _modes(np.array([energy]), temp, 0.2)[0] == pytest.approx(direct, rel=1e-5)


def test_current_over_a_high_barrier_matches_the_textbook():
    # Ballistic transistor: q * (electrons at the barrier top) / 2 * (average thermal speed).
    d = replace(BASE, channel_length_nm=20.0, temperature_k=350.0)
    kt, mass = KB * 350.0, 0.2 * M0
    top = channel_currents(d)["barrier_ev"]
    density = 2 * mass * kt / (math.pi * HBAR**2)
    expected = Q * density / 2 * math.sqrt(2 * kt / (math.pi * mass)) * math.exp(-top * Q / kt) * 84e-9
    assert channel_currents(d)["over_a"] == pytest.approx(expected, rel=1e-3, abs=0)


def test_no_voltage_no_current():
    d = replace(BASE, vdd_v=1e-9, gate_voltage_v=0.0)
    assert abs(channel_currents(d)["over_a"]) < 1e-6 * channel_currents(BASE)["over_a"]
    half, full = (channel_currents(replace(BASE, channel_length_nm=20.0, vdd_v=v))["over_a"] for v in (KB * 300 / Q, 1.0))
    top = [channel_currents(replace(BASE, channel_length_nm=20.0, vdd_v=v))["barrier_ev"] for v in (KB * 300 / Q, 1.0)]
    assert half / full == pytest.approx((1 - math.exp(-1)) * math.exp((top[1] - top[0]) * Q / (KB * 300)), rel=1e-3)


def test_shorter_channels_leak_much_more():
    for temp in (250.0, 400.0):
        total = [at(length, temp)["leakage_na_per_um"] for length in (5.0, 7.0, 9.0, 12.0)]
        assert total == sorted(total, reverse=True)
        assert total[0] > 50 * total[1] > 50 * total[2]
    barriers = [at(length)["barrier_ev"] for length in (5.0, 7.0, 9.0, 20.0)]
    assert barriers == sorted(barriers)


def test_heat_acts_mostly_over_the_barrier():
    cold, hot = at(9.0, 250.0), at(9.0, 400.0)
    assert hot["subthreshold_a"] / cold["subthreshold_a"] > 10 * hot["source_drain_tunneling_a"] / cold["source_drain_tunneling_a"]
    assert hot["gate_direct_tunneling_a"] == cold["gate_direct_tunneling_a"]


def test_each_path_is_the_largest_somewhere():
    assert at(6.0, 300.0)["largest_path"] == "through the barrier"
    assert at(14.0, 400.0)["largest_path"] == "over the barrier"
    assert at(14.0, 250.0)["largest_path"] == "through the gate insulation"


def test_swing_reaches_its_limit_in_a_long_channel():
    long = replace(BASE, channel_length_nm=20.0)
    assert swing_mv_per_decade(long) == pytest.approx(1000 * math.log(10) * KB * 300 / Q, rel=0.02)
    assert swing_mv_per_decade(BASE) > 100
    slimmer = replace(BASE, fin_thickness_nm=3.0)
    assert swing_mv_per_decade(slimmer) < swing_mv_per_decade(BASE)


def test_gate_current():
    edge = 84e-3 * 2e-3  # square micrometers of overlap
    assert gate_current(BASE) == pytest.approx(1e-8 * edge, abs=0)
    assert gate_current(replace(BASE, channel_length_nm=14.0)) == gate_current(BASE)
    thin = gate_current(replace(BASE, gate_oxide_thickness_nm=1.0)) / gate_current(BASE)
    k = math.sqrt(2 * 0.2 * M0 * Q) / HBAR
    action = lambda t: 4 / 3 * k * t * (1.5**1.5 - 0.8**1.5) / 0.7
    assert thin == pytest.approx(math.exp(action(1.3e-9) - action(1.0e-9)), rel=1e-4)
    assert gate_current(replace(BASE, vdd_v=0.5)) < 0.5 / 0.7 * gate_current(BASE)
    assert gate_current(replace(BASE, gate_voltage_v=0.3, vdd_v=0.2)) == 0


def test_parts_add_up_and_scale_with_the_fin():
    r = at()
    assert r["total_leakage_a"] == pytest.approx(sum(r[k] for k in PATHS), abs=0)
    assert r["static_power_w"] == pytest.approx(0.7 * r["total_leakage_a"], abs=0)
    assert r["leakage_na_per_um"] == pytest.approx(1e9 * r["total_leakage_a"] / 0.084)
    tall = at(fin_height_nm=82.0)
    assert tall["total_leakage_a"] == pytest.approx(2 * r["total_leakage_a"], abs=0)
    assert len(sweep([5, 9], [250, 300, 400], BASE)) == 6


def test_result_does_not_depend_on_the_grid(monkeypatch):
    import finfet_leakage.model as model
    fine = lambda d, points=801: barrier_profile(d, 6401)
    before = channel_currents(BASE)
    monkeypatch.setattr(model, "barrier_profile", fine)
    after = channel_currents(BASE)
    for key in before:
        assert after[key] == pytest.approx(before[key], rel=0.002, abs=0)


def test_bad_devices_are_refused():
    BASE.validate()
    for item in fields(FinFET):
        with pytest.raises(ValueError, match="finite"):
            replace(BASE, **{item.name: math.nan}).validate()
        if item.name != "gate_voltage_v":
            with pytest.raises(ValueError, match="positive"):
                replace(BASE, **{item.name: 0.0}).validate()
    for change, message in (({"channel_length_nm": 21.0}, "below 10 nm"), ({"gate_voltage_v": 0.7}, "off"), ({"gate_voltage_v": -0.1}, "off"),
                            ({"gate_oxide_k": 50.0}, "dielectric"), ({"valley_count": 1.5}, "whole")):
        with pytest.raises(ValueError, match=message):
            leakage_components(replace(BASE, **change))


def test_command_line(tmp_path):
    path = tmp_path / "device.json"
    path.write_text(json.dumps({"device": {"fin_thickness_nm": 3.0}, "channel_lengths_nm": [6, 12], "temperatures_k": [250, 400]}))
    command = [sys.executable, "-m", "finfet_leakage", "--input", str(path), "--output", str(tmp_path / "out")]
    subprocess.run(command, check=True, capture_output=True)
    with (tmp_path / "out" / "leakage_sweep.csv").open() as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 4 and float(rows[0]["total_leakage_a"]) == pytest.approx(at(6.0, 250.0, fin_thickness_nm=3.0)["total_leakage_a"], rel=1e-4, abs=0)
    assert json.loads((tmp_path / "out" / "summary.json").read_text())["largest_path"]["250 K"]["6 nm"] == "through the barrier"
    assert (tmp_path / "out" / "leakage_profile.png").read_bytes().startswith(b"\x89PNG")
    path.write_text(json.dumps({"device": {"threshold_v": 0.3}, "channel_lengths_nm": [6], "temperatures_k": [300]}))
    bad = subprocess.run(command, capture_output=True, text=True)
    assert bad.returncode == 2 and "Traceback" not in bad.stderr
