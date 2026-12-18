"""Pytest wrapper around the Icarus DDS sim."""

import tempfile
from pathlib import Path

import numpy as np
import pytest

import main as m

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def samps():
    workdir = Path(tempfile.mkdtemp(prefix="dds45_test_"))
    try:
        yield m.build_and_run(m.FTW1, ROOT / "rtl", workdir)
    finally:
        import shutil
        shutil.rmtree(workdir, ignore_errors=True)


def test_peak_bin_and_sfdr(samps):
    k, spec = m.fft_peak_bin(samps)
    assert k == m.BIN1
    assert m.sfdr_db(spec, k) >= 80


def test_amplitude_and_mean(samps):
    assert 2040 <= int(np.abs(samps).max()) <= 2047
    assert abs(float(np.mean(samps))) < 5


def test_golden_model(samps):
    gold = m.golden_samples(m.FTW1, 64)
    assert max(abs(a - b) for a, b in zip(samps[:64], gold)) <= 1
