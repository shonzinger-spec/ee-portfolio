import csv
import json

import numpy as np
import pytest

from optimizer import Device, Inverter, Layout, sweep, write_results


def evaluate(rg, device=None, layout=None, inverter=None):
    rows, _ = sweep(np.array([rg, rg + 0.1]), device, layout, inverter)
    return rows[0]


def test_gate_resistance_slows_edges_and_reduces_peak_voltage():
    low = evaluate(1.0)
    high = evaluate(7.0)
    assert high["current_transition_ns"] > low["current_transition_ns"]
    assert high["commutation_didt_a_per_ns"] < low["commutation_didt_a_per_ns"]
    assert high["peak_vds_v"] < low["peak_vds_v"]
    assert high["turn_on_energy_mj"] > low["turn_on_energy_mj"]
    assert high["peak_dvdt_v_per_ns"] < low["peak_dvdt_v_per_ns"]


def test_more_commutation_inductance_increases_overshoot():
    nominal = evaluate(3.0)
    larger_l = evaluate(3.0, layout=Layout(commutation_inductance_h=60e-9))
    assert larger_l["peak_vds_v"] > nominal["peak_vds_v"]


def test_feasibility_screen_selects_lowest_loss_resistor_that_passes():
    rows, best = sweep(
        np.linspace(0.5, 12.0, 20),
        inverter=Inverter(max_voltage_fraction=0.7),
    )
    assert any(not row["feasible"] for row in rows)
    assert any(row["feasible"] for row in rows)
    assert best is not None
    assert best["feasible"]
    assert best["gate_resistance_ohm"] > rows[0]["gate_resistance_ohm"]


def test_loss_components_and_interleaving_scaling_are_nonnegative():
    one = evaluate(4.0, inverter=Inverter(interleaved_lanes=1))
    two = evaluate(4.0, inverter=Inverter(interleaved_lanes=2))
    assert one["turn_on_energy_mj"] >= 0
    assert one["turn_off_energy_mj"] >= 0
    assert one["gate_drive_loss_w"] > 0
    assert two["conduction_loss_w"] == pytest.approx(one["conduction_loss_w"] / 2)
    # Parallel lanes share phase current, so ideal overlap energy nearly
    # cancels the device-count factor; independent parasitic loops add a small
    # nonlinear difference around that first-order scaling.
    assert two["switching_loss_w"] == pytest.approx(one["switching_loss_w"], rel=0.02)


def test_invalid_sweep_rejected():
    with pytest.raises(ValueError, match="strictly increasing"):
        sweep(np.array([2.0, 1.0]))
    with pytest.raises(ValueError, match="finite and > 0"):
        sweep(np.array([0.0, 1.0]))
    with pytest.raises(ValueError, match="commutation_resistance_ohm"):
        sweep(np.array([1.0, 2.0]), layout=Layout(commutation_resistance_ohm=-1.0))
    with pytest.raises(ValueError, match="must be an integer"):
        sweep(np.array([1.0, 2.0]), inverter=Inverter(interleaved_lanes=1.5))


def test_write_results_emits_machine_readable_artifacts(tmp_path):
    rows, best = sweep(np.linspace(0.5, 12.0, 5))
    write_results(tmp_path, rows, best, Device(), Layout(), Inverter())
    with (tmp_path / "sweep.csv").open(newline="", encoding="utf-8") as stream:
        parsed_rows = list(csv.DictReader(stream))
    summary = json.loads((tmp_path / "summary.json").read_text(encoding="utf-8"))
    with (tmp_path / "transient.csv").open(newline="", encoding="utf-8") as stream:
        transient = list(csv.DictReader(stream))
    assert len(parsed_rows) == 5
    assert len(summary["results"]) == 5
    assert len(transient) > 1000
    assert {row["event"] for row in transient} == {"turn_on", "turn_off"}
    assert all(np.isfinite(float(row[key])) for row in transient for key in ("time_ns", "vds_v", "device_current_a"))
    turn_off_vds = [float(row["vds_v"]) for row in transient if row["event"] == "turn_off"]
    assert max(turn_off_vds) >= Inverter().dc_bus_v
    assert (tmp_path / "tradeoff.svg").read_text(encoding="utf-8").startswith("<?xml")
    if summary["best_feasible_candidate"]:
        assert summary["best_feasible_candidate"]["feasible"] is True
