"""Host-compiled tests for the ESC firmware template.

Builds firmware/esc.c + test_host/host_main.c with clang (once per
session), parses the trace, and asserts the key behaviors directly.
"""

import tempfile
from pathlib import Path

import pytest

import main as drv


@pytest.fixture(scope="session")
def trace():
    tmp = Path(tempfile.mkdtemp())
    return drv.parse_trace(drv.build_and_run(tmp))


def test_config(trace):
    assert trace["cfg"] == (100, 4)


def test_comm_table(trace):
    assert len(trace["table"]) == 6
    for row in trace["table"].values():
        assert sorted(row) == [-1, 0, 1]
    assert len(set(trace["table"].values())) == 6


def test_sector_mapping(trace):
    for s in range(6):
        assert trace["sector"][s] == s


def test_no_shoot_through(trace):
    for r in trace["tick"] + trace["brake"]:
        for i in range(3):
            assert not (r["hi"][i] and r["lo"][i])


def test_dead_time_on_pwm_edge(trace):
    rows = trace["tick"]
    dead = trace["cfg"][1]
    for k in range(len(rows) - 1):
        if rows[k]["hi"][0] == 1 and rows[k + 1]["hi"][0] == 0:
            gap = 0
            j = k + 1
            while j < len(rows) and rows[j]["lo"][0] == 0:
                gap += 1
                j += 1
            assert gap >= dead


def test_active_freewheeling(trace):
    rows = trace["tick"][:trace["cfg"][0]]
    dead = trace["cfg"][1]
    off = [r for r in rows if r["hi"][0] == 0]
    fw = [r for r in off if r["fw"] == 1 and r["lo"][0] == 1]
    assert len(fw) == len(off) - dead


def test_duty_linearity(trace):
    for p, on in trace["duty"].items():
        assert abs(on - p) <= 1


def test_brake_mode(trace):
    for r in trace["brake"]:
        assert r["hi"] == (0, 0, 0)
        assert r["lo"] == (1, 1, 1)
        assert r["fw"] == 1


def test_full_run_passes():
    results, _metrics, ok = drv.run_checks(make_plots=False)
    assert ok and all(p for _c, p in results)
