import csv
import json
import math
import subprocess
import sys
from dataclasses import fields, replace

import numpy as np
import pytest

from sram_snm import model
from sram_snm.model import (Cell, drain_current, extract_snm, lobes, mismatch, node_current, sigmas_to_failure, simulate,
                            transfer_curve, write_margin)

CELL = Cell()


def halve(low, high, above):
    """Find where `above` changes from false to true."""
    for _ in range(12):
        middle = (low + high) / 2
        low, high = (low, middle) if above(middle) else (middle, high)
    return (low + high) / 2


def test_transistor_by_hand():
    assert drain_current(0.8, 0.8, 0.0, 2e-4, 0.3) == pytest.approx(0.5 * 2e-4 * 0.25)
    assert drain_current(0.8, 0.1, 0.0, 2e-4, 0.3) == pytest.approx(2e-4 * (0.5 * 0.1 - 0.005))
    assert drain_current(1.0, 0.5, 0.2, 2e-4, 0.3) == pytest.approx(2e-4 * (0.5 * 0.3 - 0.045))
    assert drain_current(0.3, 0.8, 0.0, 2e-4, 0.3) == 0


def test_node_current_by_hand():
    # Gate low: pull-up charges the node. Gate high: pull-down empties it.
    assert node_current(CELL, 0.0, 0.2, 0.0, 0.0) == pytest.approx(0.5 * 110e-6 * 0.55**2)
    assert node_current(CELL, 0.8, 0.1, 0.0, 0.0) == pytest.approx(-180e-6 * (0.55 * 0.1 - 0.005))
    # Access transistor: current flows from the bit line into a low node, and out of a high one.
    still = replace(CELL, beta_n=1e-30, beta_p=1e-30)
    assert node_current(still, 0.4, 0.1, 0.8, 0.8) == pytest.approx(0.5 * 130e-6 * (0.8 - 0.1 - 0.25)**2)
    assert node_current(still, 0.4, 0.8, 0.0, 0.8) == pytest.approx(-0.5 * 130e-6 * 0.55**2)
    shifted = node_current(CELL, 0.5, 0.4, 0.8, 0.8, (0.01, 0.02, 0.03))
    each = replace(CELL, vtn_v=0.26, vtp_abs_v=0.27)
    other = replace(CELL, vtn_v=0.28)
    assert shifted == pytest.approx(node_current(each, 0.5, 0.4, 0.0, 0.0) + node_current(other, 0.5, 0.4, 0.8, 0.8)
                                    - node_current(other, 0.5, 0.4, 0.0, 0.0))


def test_transfer_curve_settles_every_node():
    x = np.linspace(0, 0.8, 41)
    for wordline, bitline in ((0, 0), (0.8, 0.8), (0.8, 0.0)):
        y = transfer_curve(CELL, x, wordline, bitline)
        assert abs(node_current(CELL, x, y, bitline, wordline)).max() < 1e-10 or bitline == 0
        assert np.all(np.diff(y) <= 1e-9)
    hold = transfer_curve(CELL, x, 0, 0)
    assert hold[0] == pytest.approx(0.8) and hold[-1] == pytest.approx(0, abs=1e-9)


def test_margin_of_ideal_switches(monkeypatch):
    monkeypatch.setattr(model, "transfer_curve", lambda c, x, *_: np.where(x < 0.5, 1.0, 0.0))
    assert extract_snm(Cell(vdd_v=1.0), "hold", 2001)["snm_v"] == pytest.approx(0.5, abs=2e-3)
    monkeypatch.setattr(model, "transfer_curve", lambda c, x, *_: np.where(x < 0.3, 1.0, 0.0))
    assert extract_snm(Cell(vdd_v=1.0), "hold", 2001)["snm_v"] == pytest.approx(0.3, abs=2e-3)


@pytest.mark.parametrize("cell", [CELL, Cell(vdd_v=0.6), Cell(beta_access=250e-6, vtn_v=0.3)])
@pytest.mark.parametrize("mode", ["hold", "read"])
def test_margin_is_the_noise_that_upsets_the_cell(cell, mode):
    flips = lambda noise: simulate(cell, mode, 60, noise_v=noise)["stored_bit"] == 0
    assert extract_snm(cell, mode)["snm_v"] == pytest.approx(halve(0, 0.5, flips), abs=0.0007)


@pytest.mark.parametrize("cell", [CELL, Cell(vdd_v=0.6), Cell(beta_access=250e-6)])
def test_write_margin_is_the_bit_line_voltage_that_flips_the_cell(cell):
    keeps = lambda bitline: simulate(cell, "write", 60, bitline_q_v=bitline)["stored_bit"] == 1
    assert write_margin(cell) == pytest.approx(halve(0, cell.vdd_v, keeps), abs=0.0007)


def test_weak_access_cannot_write_and_strong_access_disturbs_reads():
    weak = replace(CELL, beta_access=40e-6)
    assert write_margin(weak) == 0
    assert simulate(weak, "write")["stored_bit"] == 1
    cells = [replace(CELL, beta_access=b * 1e-6) for b in (80, 130, 200, 300)]
    reads, writes = [extract_snm(c, "read")["snm_v"] for c in cells], [write_margin(c) for c in cells]
    assert reads == sorted(reads, reverse=True) and writes == sorted(writes)


def test_cell_over_time():
    for start, bit in (((0.8, 0.0), 1), ((0.0, 0.8), 0), ((0.5, 0.3), 1), ((0.3, 0.5), 0)):
        for mode in ("hold", "read"):
            assert simulate(CELL, mode, initial=start)["stored_bit"] == bit
        assert simulate(CELL, "write", initial=start)["stored_bit"] == 0
    held = simulate(CELL, "hold", initial=(0.0, 0.0), duration_ns=0.001)
    # Both nodes start at 0 V: the pull-ups charge them at a known rate.
    assert held["final_q_v"] == pytest.approx(0.5 * 110e-6 * 0.55**2 / 1.5e-15 * 1e-12, rel=0.02)
    read = simulate(CELL, "read")
    assert 0.05 < read["final_qb_v"] < 0.25 < 0.75 < read["final_q_v"]


def test_uneven_cell():
    nudge = (0.05, 0, 0, 0, 0, 0)
    one, zero, *_ = lobes(CELL, 0.0, 0.0, 0.0, nudge)
    mirrored = lobes(CELL, 0.0, 0.0, 0.0, nudge[3:] + nudge[:3])
    assert one != pytest.approx(zero, abs=0.005)
    assert (one, zero) == pytest.approx((mirrored[1], mirrored[0]), abs=1e-4)
    assert one > zero  # inverter A with a weak pull-down keeps its output Q high more easily
    assert extract_snm(CELL, "hold", shifts=nudge)["snm_v"] == pytest.approx(zero)


def test_mismatch_study():
    exact = mismatch(CELL, 0.0, 3, points=301)
    assert exact["read"] == pytest.approx([extract_snm(CELL, "read")["snm_v"]] * 3)
    small, large = mismatch(CELL, 0.01, 60), mismatch(CELL, 0.02, 60)
    for key in ("hold", "read", "write"):
        assert np.std(large[key]) == pytest.approx(2 * np.std(small[key]), rel=0.25)
    assert np.mean(large["read"]) < np.mean(small["read"]) < exact["read"][0]
    assert np.array_equal(small["write"], mismatch(CELL, 0.01, 60)["write"])
    shifts = np.random.default_rng(108).normal(0, 0.01, (60, 6))
    assert small["write"][7] == pytest.approx(write_margin(CELL, shifts[7], 121))
    assert sigmas_to_failure(np.array([2.0, 4.0, 6.0])) == pytest.approx(2.0)
    assert sigmas_to_failure(np.ones(4)) == math.inf


def test_bad_inputs_are_refused():
    for item in fields(Cell):
        for bad in (math.nan, 0, -1):
            with pytest.raises(ValueError, match="finite and positive"):
                replace(CELL, **{item.name: bad}).validate()
    with pytest.raises(ValueError, match="both thresholds"):
        extract_snm(Cell(vdd_v=0.5))
    with pytest.raises(ValueError, match="mode"):
        simulate(CELL, "erase")
    for sigma, cells in ((math.nan, 10), (-0.1, 10), (0.01, 1)):
        with pytest.raises(ValueError, match="spread"):
            mismatch(CELL, sigma, cells)


def test_command_line(tmp_path):
    path = tmp_path / "cell.json"
    path.write_text(json.dumps({"vdd_v": 0.7, "beta_access": 40e-6}))
    command = [sys.executable, "-m", "sram_snm", "--input", str(path), "--output", str(tmp_path / "out"), "--cells", "20"]
    subprocess.run(command, check=True, capture_output=True)
    report = json.loads((tmp_path / "out" / "summary.json").read_text())
    assert report["write_success"] is False and report["write_margin_v"] == 0
    with (tmp_path / "out" / "mismatch.csv").open() as f:
        rows = {r["margin"]: r for r in csv.DictReader(f)}
    assert int(rows["write margin"]["failed_cells"]) > 5 and int(rows["hold margin"]["failed_cells"]) == 0
    for name in ("butterfly.png", "transients.png", "snm_vs_vdd.png", "mismatch.png"):
        assert (tmp_path / "out" / name).read_bytes().startswith(b"\x89PNG")
    bad = subprocess.run(command + ["--mismatch-mv", "nan"], capture_output=True, text=True)
    assert bad.returncode == 2 and "Traceback" not in bad.stderr
