"""Pytest wrapper around the Icarus Verilog flow (16-bit full + 32-bit)."""

import tempfile
from pathlib import Path

import pytest

import main as m

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def runs():
    workdir = Path(tempfile.mkdtemp(prefix="lfsr49_test_"))
    try:
        yield {"16": m.build_and_run(16, ROOT / "rtl", workdir),
               "32": m.build_and_run(32, ROOT / "rtl", workdir)}
    finally:
        import shutil
        shutil.rmtree(workdir, ignore_errors=True)


def test_maximal_period_16(runs):
    assert int(runs["16"]["PERIOD"][0]) == 65535


def test_full_period_uniformity_and_balance(runs):
    r = runs["16"]
    assert int(r["BINMIN"][0]) == 255 and int(r["BINMAX"][0]) == 256
    assert int(r["ONES"][0]) == 32768
    assert int(r["ZERO"][0]) == 0


def test_golden_words_match_python(runs):
    for w, key in ((16, "16"), (32, "32")):
        assert int(runs[key]["GOLD"][0], 16) == m.golden_bits(w, (1 << w) - 1, 64)


def test_32bit_balance(runs):
    ones = int(runs["32"]["ONES"][0])
    n = int(runs["32"]["ONES"][2])
    assert abs(ones - n / 2) < 2500
    assert int(runs["32"]["ZERO"][0]) == 0
