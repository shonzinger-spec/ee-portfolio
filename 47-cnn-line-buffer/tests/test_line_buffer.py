"""Pytest wrapper around the Icarus line-buffer sim."""

import tempfile
from collections import Counter
from pathlib import Path

import pytest

import main as m

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def run():
    workdir = Path(tempfile.mkdtemp(prefix="lb47_test_"))
    try:
        yield m.build_and_run(ROOT / "rtl", workdir)
    finally:
        import shutil
        shutil.rmtree(workdir, ignore_errors=True)


def test_window_count_and_feed(run):
    assert int(run["meta"]["NVALID"][0]) == (m.IMG_W - 2) * (m.IMG_H - 2)
    assert int(run["meta"]["NFED"][0]) == m.IMG_W * m.IMG_H


def test_windows_match_golden(run):
    sim = [m.win_to_tuple(w) for w in run["wins"]]
    assert sim == m.golden_windows()
    assert sim[0] == (0, 1, 2, 8, 9, 10, 16, 17, 18)


def test_reuse_factor_9(run):
    sim = [m.win_to_tuple(w) for w in run["wins"]]
    cnt = Counter(p for w in sim for p in w)
    interior = [r * m.IMG_W + c for r in range(2, m.IMG_H - 2)
                for c in range(2, m.IMG_W - 2)]
    assert interior and all(cnt[p] == 9 for p in interior)
