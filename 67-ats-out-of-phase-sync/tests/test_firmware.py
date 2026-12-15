"""Unit tests for the ATS validation driver (compile + scenario parse)."""

import math
import tempfile
from pathlib import Path

import pytest

import main as drv


@pytest.fixture(scope="module")
def traces():
    tmp = Path(tempfile.mkdtemp())
    exe = drv.build_exe(tmp)
    tr = {name: drv.run_scenario(exe, name) for name in drv.SCENARIOS}
    return tr


def test_cfg(traces):
    assert traces["A_inphase"]["cfg"] == (8000.0, 60.0, 15.0, 40.0)


def test_zero_crossing_count_and_accuracy(traces):
    A = traces["A_inphase"]
    exp = drv.expected_crossings(59.97)
    assert len(A["zc_u"]) == len(exp)
    assert max(abs(z - e) for z, e in zip(A["zc_u"], exp)) < 0.2 / 8000.0


def test_freq_estimate(traces):
    A = traces["A_inphase"]
    assert abs(A["freq_u"][-1] - 59.97) < 0.05
    assert abs(A["freq_g"][-1] - 59.97) < 0.05


def test_phase_estimate_signed(traces):
    H = traces["H_30deg"]
    assert abs(H["phase"][-1] + 30.0) < 0.5      # gen leads +30 -> -30


def test_interlock_decisions(traces):
    assert traces["A_inphase"]["cmd"][:2] == ("ALLOW", "OK")
    assert traces["B_120deg"]["cmd"][:2] == ("BLOCK", "PHASE")
    assert traces["C_20deg"]["cmd"][:2] == ("BLOCK", "PHASE")
    assert traces["D_10deg"]["cmd"][0] == "ALLOW"
    assert traces["E_gen65Hz"]["cmd"][:2] == ("BLOCK", "FREQ")
    assert traces["F_lowvolt"]["cmd"][:2] == ("BLOCK", "VOLT")
    assert traces["G_early"]["cmd"][:2] == ("BLOCK", "NO_SYNC")


def test_break_before_make(traces):
    A = traces["A_inphase"]
    assert [s for s, _ in A["sw"]] == ["OPEN", "GEN"]
    assert not any(u == 1 and g == 1 for _n, _s, u, g in A["tick"])
    n_open = sum(1 for t in A["tick"] if t[1] == "OPEN")
    assert n_open >= 40
    B = traces["B_120deg"]
    assert all(u == 1 and g == 0 for n, _s, u, g in B["tick"] if n >= 1000)
