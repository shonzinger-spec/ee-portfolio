import csv
import json
import math
import subprocess
import sys
from dataclasses import fields, replace
from pathlib import Path

import numpy as np
import pytest
from scipy.integrate import solve_ivp

from optimizer import Device, Edges, Inverter, Layout, Ringing, evaluate, gate_edges, load, ring, sweep, switching_energy, turn_off_waveform

ROOT = Path(__file__).resolve().parents[1]
D, L, INV = Device(), Layout(), Inverter()
ROOMY = replace(INV, max_voltage_fraction=1.0, max_dvdt_v_per_ns=1e6)


def test_gate_times_by_hand():
    # 5.2 ohm in all. 3/8 of the source charge lies below the threshold, so 50 nC move the current; its mean gate voltage is 5.5 V.
    e = gate_edges(D, 3.0)
    assert [e.current_rise_s, e.voltage_fall_s, e.voltage_rise_s, e.current_fall_s] == pytest.approx([50e-9 * 5.2 / 9.5, 55e-9 * 5.2 / 7, 55e-9 * 5.2 / 12, 50e-9 * 5.2 / 9.5])


def test_energy_by_hand():
    d, layout = replace(D, coss_effective_f=100e-12), Layout(commutation_inductance_h=20e-9)
    e, r = Edges(20e-9, 30e-9, 40e-9, 25e-9), Ringing(np.zeros(1), np.zeros(1), np.zeros(1), 0.0, 0.0, 2e-9)
    on, off = switching_energy(d, layout, 500.0, np.array([40.0, 1.0]), e, r)
    stored = 25e-6
    assert on[0] == pytest.approx((500 - 40) * 40 * 10e-9 + 500 * 40 * 15e-9 + 500 * 120e-9 * .8 + stored)
    assert off[0] == pytest.approx(500 * 40 * 20e-9 - stored + 500 * 40 * 12.5e-9 + 1600 * 2e-9)
    assert off[1] == pytest.approx(500 * 12.5e-9 + 2e-9)  # a small current only charges the capacitances


@pytest.mark.parametrize("fall", [5e-9, 30e-9, 120e-9])
def test_ringing_against_a_general_solver(fall):
    layout = Layout(30e-9, .8)
    r = ring(D, layout, fall)
    def rates(t, x):
        channel = max(0.0, 1 - t / fall)
        return [(-.8 * x[0] - x[1]) / 30e-9, (x[0] - channel) / D.coss_effective_f]
    want = solve_ivp(rates, (0, r.time_s[-1]), [1, 0], t_eval=r.time_s, rtol=1e-10, atol=1e-12, max_step=fall / 50).y
    assert r.voltage_ohm == pytest.approx(want[1], abs=2e-4 * r.peak_ohm) and r.channel == pytest.approx(np.maximum(0, 1 - r.time_s / fall), abs=1e-9)
    assert r.peak_ohm == pytest.approx(want[1].max(), rel=1e-3) and r.overlap_ohm_s == pytest.approx(np.trapezoid(want[1] * r.channel, r.time_s), rel=1e-3)
    assert r.slope_ohm_per_s == pytest.approx(np.abs(want[0] - np.maximum(0, 1 - r.time_s / fall)).max() / D.coss_effective_f, rel=1e-3)


def test_spike_without_resistance():
    # Sudden turn-off: the energy of the loop inductance goes into the capacitance, so the spike is I sqrt(L/C). Slow: twice L di/dt.
    lossless = Layout(30e-9, 0.0)
    z = math.sqrt(30e-9 / D.coss_effective_f)
    assert ring(D, lossless, 1e-12).peak_ohm == pytest.approx(z, rel=2e-3) and ring(D, lossless, 1e-6).peak_ohm == pytest.approx(2 * 30e-9 / 1e-6, rel=2e-3)


def test_inverter_losses_by_hand():
    r = evaluate(4.0, D, L, INV)
    e = gate_edges(D, 4.0)
    angle = np.linspace(0, math.pi, 20001)
    on, off = switching_energy(D, L, 800.0, 45 * np.sin(angle), e, ring(D, L, e.current_fall_s))
    mean = np.trapezoid(on + off, angle) / math.pi
    assert r["switching_loss_w"] == pytest.approx(6 * 20000 * mean, rel=1e-3) and r["turn_on_energy_mj"] + r["turn_off_energy_mj"] == pytest.approx(1e3 * mean, rel=1e-3)
    assert r["gate_loss_w"] == pytest.approx(12 * 20000 * 190e-9 * 19) and r["conduction_loss_w"] == pytest.approx(3 * (90 / math.sqrt(2)) ** 2 * .018 / 2)
    assert r["total_loss_w"] == pytest.approx(r["switching_loss_w"] + r["gate_loss_w"] + r["conduction_loss_w"])


def test_spikes_are_judged_at_the_peak_current():
    r, e = evaluate(4.0, D, L, INV), gate_edges(D, 4.0)
    one = ring(D, L, e.current_fall_s)
    assert r["peak_vds_v"] == pytest.approx(800 + 45 * one.peak_ohm) and r["ringing_v_per_ns"] == pytest.approx(45 * one.slope_ohm_per_s / 1e9)
    assert r["turn_on_v_per_ns"] == pytest.approx(800 / e.voltage_fall_s / 1e9) and r["turn_off_v_per_ns"] == pytest.approx(800 / e.voltage_rise_s / 1e9)
    fast = evaluate(.5, D, L, INV)
    assert fast["turn_off_v_per_ns"] == pytest.approx(45 / (2 * 650e-12) / 1e9)  # the current cannot charge the capacitances faster
    assert fast["fastest_v_per_ns"] == max(fast[k] for k in ("turn_on_v_per_ns", "turn_off_v_per_ns", "ringing_v_per_ns"))


def test_best_resistor_lies_exactly_on_the_limit():
    for count in (5, 24, 60):
        rows, best = sweep(np.linspace(.5, 12, count))
        assert best["gate_resistance_ohm"] == pytest.approx(10.05, abs=.01) and best["peak_vds_v"] == pytest.approx(840, abs=1e-3) and best["allowed"]
        assert all(r["allowed"] == (r["gate_resistance_ohm"] >= best["gate_resistance_ohm"] - 1e-6) for r in rows)
        assert all(b["total_loss_w"] > a["total_loss_w"] for a, b in zip(rows, rows[1:]))
    by_speed = sweep(np.linspace(.5, 12, 24), inv=replace(ROOMY, max_dvdt_v_per_ns=20.0))[1]
    assert by_speed["fastest_v_per_ns"] == pytest.approx(20, rel=1e-6) and by_speed["peak_vds_v"] > 850
    assert sweep([.5, 2], inv=ROOMY)[1]["gate_resistance_ohm"] == .5 and sweep([.5, 2], inv=replace(INV, max_voltage_fraction=.67))[1] is None


def test_waveform():
    t, v, i = turn_off_waveform(10.0, D, L, INV)
    r = evaluate(10.0, D, L, INV)
    assert np.all(np.diff(t) > 0) and v[0] == 0 and v.max() == pytest.approx(r["peak_vds_v"]) and i[-1] == 0
    assert i[0] == pytest.approx(45 - 2 * 650e-12 * 800 / gate_edges(D, 10.0).voltage_rise_s) and i[2] == pytest.approx(45)


def test_bad_input_is_refused():
    for item in (D, L, INV):
        for f in fields(item):
            bad = [math.nan, True] + ([-9.0] if f.name != "gate_off_v" else [])
            for value in bad:
                with pytest.raises(ValueError, match=f.name):
                    replace(item, **{f.name: value})
    for item, change in ((D, {"gate_threshold_v": 9.0}), (D, {"gate_off_v": 4.0}), (D, {"total_gate_charge_c": 1e-7}), (INV, {"parallel_lanes": 1.5}), (INV, {"max_voltage_fraction": 1.1})):
        with pytest.raises(ValueError):
            replace(item, **change)
    for values in ([2, 1], [1], [-1, 1], [1, math.nan], [[1, 2]]):
        with pytest.raises(ValueError, match="resistor"):
            sweep(values)


def test_command_line(tmp_path):
    assert load(ROOT / "examples/demo.json") == (D, L, INV)
    command = [sys.executable, str(ROOT / "optimizer.py"), "--out", str(tmp_path)]
    run = subprocess.run([*command, "--points", "6"], check=True, capture_output=True, text=True)
    rows, best = sweep(np.linspace(.5, 12, 6))
    assert "10.05 ohm" in run.stdout and json.loads((tmp_path / "summary.json").read_text())["smallest_allowed_resistor"]["total_loss_w"] == pytest.approx(best["total_loss_w"])
    with (tmp_path / "sweep.csv").open() as f:
        table = list(csv.DictReader(f))
    assert [float(r["peak_vds_v"]) for r in table] == pytest.approx([r["peak_vds_v"] for r in rows]) and [r["allowed"] for r in table] == ["False"] * 5 + ["True"]
    with (tmp_path / "turn_off.csv").open() as f:
        assert max(float(r["vds_v"]) for r in csv.DictReader(f)) == pytest.approx(840, abs=.01)
    assert (tmp_path / "gate_resistance_sweep.png").read_bytes().startswith(b"\x89PNG")
    (tmp_path / "none.json").write_text('{"inverter": {"max_voltage_fraction": 0.67}}')
    assert "no resistor" in subprocess.run([*command, "--config", str(tmp_path / "none.json")], check=True, capture_output=True, text=True).stdout
    for name, text in (("a", '{"device": {"vds_on_v": 2}}'), ("b", '{"motor": {}}')):
        (tmp_path / f"{name}.json").write_text(text)
        r = subprocess.run([*command, "--config", str(tmp_path / f"{name}.json")], capture_output=True, text=True)
        assert r.returncode == 2 and "Traceback" not in r.stderr
