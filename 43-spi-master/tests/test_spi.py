"""Pytest wrapper around the Icarus SPI-master sim."""

import tempfile
from pathlib import Path

import pytest

import main as m

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def run():
    workdir = Path(tempfile.mkdtemp(prefix="spi43_test_"))
    try:
        yield m.build_and_run(ROOT / "rtl", workdir)
    finally:
        import shutil
        shutil.rmtree(workdir, ignore_errors=True)


def test_data_integrity_all_modes(run):
    assert all(r["rx"] == r["tx"] for r in run["res"])
    assert all(r["srx"] == r["tx"] for r in run["res"])


def test_idle_level_and_edges(run):
    assert all(r["idle"] == m.MODES[i][0] for i, r in enumerate(run["res"]))
    assert all(r["edges"] == 16 for r in run["res"])


def test_timing_and_done(run):
    assert all(abs(r["cycles"] - (16 * (r["div"] + 1) + 2)) <= 6
               for r in run["res"])
    assert run["ndones"] == 5
