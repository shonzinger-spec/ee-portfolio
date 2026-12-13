"""Crossover bank: the complementary-pair identity |LP|^2 + |HP|^2 = 1, the
documented tree structure, band edges at -3 dB, hand-computed band centres,
the warped-Butterworth skirt and group delay."""

import numpy as np
import pytest
from scipy import signal as sp_signal

from hearing_dsp import (
    BAND_EDGE_FREQS_HZ, band_center_freqs_hz, band_group_delay_s,
    band_power_sum_deviation, band_response_db, design_band_sections,
    design_edge_pair, validate_edges,
)

FS = 16000.0
EDGES = BAND_EDGE_FREQS_HZ          # (150, 300, 600, 1200, 2400, 4800) Hz
SECTIONS = design_band_sections(EDGES, FS)


def _resp(sos, f_hz):
    """|H(f)| (linear) of one SOS cascade at f_hz."""
    _, h = sp_signal.sosfreqz(sos, worN=np.atleast_1d(np.asarray(f_hz, float)),
                              fs=FS)
    return np.abs(h)


def test_edge_pair_complementarity_is_exact():
    """Eq. 1 by hand: both sections of a split are 2nd-order Butterworth at the
    same warped corner, so |LP|^2 + |HP|^2 = 1 at every frequency to float
    precision (the identity the whole flat-power-sum tree is built on)."""
    lp, hp = design_edge_pair(1000.0, FS)
    grid = np.geomspace(5.0, 7990.0, 3000)
    dev = np.max(np.abs(_resp(lp, grid) ** 2 + _resp(hp, grid) ** 2 - 1.0))
    assert dev <= 1e-12


def test_edge_pair_corner_is_minus_3db():
    """At its own corner each section is exactly half power: -3.0103 dB
    (|H|^2 = 1/2), the analogue prototype value carried through the bilinear
    transform."""
    lp, hp = design_edge_pair(1000.0, FS)
    assert float(_resp(lp, 1000.0)[0]) == pytest.approx(
        10 ** (-3.0102999566 / 20), abs=1e-9)
    assert float(_resp(hp, 1000.0)[0]) == pytest.approx(
        10 ** (-3.0102999566 / 20), abs=1e-9)


def test_tree_power_sum_exactly_flat():
    """Eq. 3: the seven leaf cascades of the binary tree sum to the input power
    spectrum - max |sum_b |H_b|^2 - 1| at float level, far under main.py's
    1e-9 tolerance."""
    grid = np.geomspace(5.0, 0.499 * FS, 4000)
    dev = band_power_sum_deviation(SECTIONS, grid, FS)
    assert dev <= 1e-12


def test_band_edges_sit_at_minus_3db():
    """Every band is within main.py's +/-0.6 dB window of -3.0 dB on its own
    edges (the exact value drifts to about -3.5 dB because the shallower
    sections earlier on the cascade droop the corner slightly)."""
    resp = band_response_db(SECTIONS, np.asarray(EDGES, float), FS)
    for b, (lo, hi) in enumerate(
            [(None, EDGES[0])]
            + [(a, c) for a, c in zip(EDGES, EDGES[1:])]
            + [(EDGES[-1], None)]):
        for e in (lo, hi):
            if e is None:
                continue
            level = float(resp[b][list(EDGES).index(e)])
            assert abs(level + 3.0) <= 0.6, f"band {b} at {e} Hz: {level:.2f} dB"


def test_band_centers_hand_values():
    """Centres: interior bands at the geometric mean of their edges
    (150*sqrt2, 300*sqrt2, ..., 2400*sqrt2), the lowest at 150/sqrt2 and the
    top at sqrt(4800 x 8000) - all hand-computed."""
    expected = (106.0660, 212.1320, 424.2641, 848.5281, 1697.0563,
                3394.1125, 6196.7734)
    centers = band_center_freqs_hz(EDGES, FS)
    for got, want in zip(centers, expected):
        assert got == pytest.approx(want, abs=0.01)


def test_tree_paths_match_documented_cascades():
    """The split order in the module docstring, verified response-for-response:
    b0 = LP@1200 x LP@300 x LP@150, b3 = LP@1200 x HP@300 x HP@600,
    b6 = HP@1200 x HP@4800 (bit-identical cascades)."""
    lp1200, hp1200 = design_edge_pair(1200.0, FS)
    lp300, hp300 = design_edge_pair(300.0, FS)
    lp150, _ = design_edge_pair(150.0, FS)
    lp600, hp600 = design_edge_pair(600.0, FS)
    _, hp4800 = design_edge_pair(4800.0, FS)
    grid = np.geomspace(20.0, 7000.0, 400)
    for band, parts in ((0, (lp1200, lp300, lp150)),
                        (3, (lp1200, hp300, hp600)),
                        (6, (hp1200, hp4800))):
        _, h_band = sp_signal.sosfreqz(SECTIONS[band], worN=grid, fs=FS)
        _, h_path = sp_signal.sosfreqz(np.vstack(parts), worN=grid, fs=FS)
        assert np.array_equal(h_band, h_path), f"band {b if False else band}"


def test_skirt_matches_warped_butterworth_closed_form():
    """2nd-order Butterworth low-pass through the exact bilinear mapping:
    |H|^2 = 1/(1 + W^4) with W = tan(pi f/fs)/tan(pi fc/fs). Hand values at
    2 x fc and 4 x fc for fc = 1 kHz: -12.9675 dB and -28.0603 dB (the digital
    skirt is steeper than the analogue 12.30/24.10 dB because of warping)."""
    lp, _ = design_edge_pair(1000.0, FS)
    for f, want in ((2000.0, -12.9675), (4000.0, -28.0603)):
        w = np.tan(np.pi * f / FS) / np.tan(np.pi * 1000.0 / FS)
        hand_db = -10.0 * np.log10(1.0 + w ** 4)
        assert hand_db == pytest.approx(want, abs=0.001)
        assert float(20.0 * np.log10(_resp(lp, f)[0])) == pytest.approx(want,
                                                                        abs=0.01)


def test_group_delay_hand_systems():
    """Group delay of a pure z^-1 is exactly one sample; a unity section has
    none; the design rejects 0 Hz and Nyquist where the phase difference is
    undefined."""
    unity = np.array([[1.0, 0.0, 0.0, 1.0, 0.0, 0.0]])
    delay1 = np.array([[0.0, 1.0, 0.0, 1.0, 0.0, 0.0]])
    assert band_group_delay_s(unity, 1000.0, FS) == pytest.approx(0.0, abs=1e-12)
    assert band_group_delay_s(delay1, 1000.0, FS) == pytest.approx(1.0 / FS,
                                                                   abs=1e-9)
    with pytest.raises(ValueError):
        band_group_delay_s(unity, 0.0, FS)
    with pytest.raises(ValueError):
        band_group_delay_s(unity, FS / 2.0, FS)


def test_group_delay_design_bounded():
    """The deepest band (three cascaded sections at low frequency) delays the
    most and stays inside main.py's 3.5 ms bound; the two-section top band is
    far quicker - both effects (depth and centre frequency) push the same way."""
    centers = band_center_freqs_hz(EDGES, FS)
    gd_ms = [1e3 * band_group_delay_s(sos, c, FS)
             for sos, c in zip(SECTIONS, centers)]
    assert max(gd_ms) < 3.5
    assert gd_ms[0] > gd_ms[6]
    assert all(g > 0.0 for g in gd_ms)


def test_validate_edges_rejects():
    """Empty, non-positive, non-increasing, and too-close-to-Nyquist edge sets
    are refused; the default set passes."""
    for bad in ((), (0.0, 300.0), (-150.0, 300.0), (300.0, 150.0),
                (150.0, 150.0), (7500.0,), (150.0, 7000.0)):
        with pytest.raises(ValueError):
            validate_edges(bad, FS)
    with pytest.raises(ValueError):
        validate_edges((150.0,), 100.0)      # 150 >= 0.8 x 50 Hz Nyquist
    validate_edges(EDGES, FS)                # the design set is fine


def test_design_edge_pair_rejects():
    """Corners must lie strictly inside (0, Nyquist)."""
    for corner in (0.0, -100.0, 8000.0, 9000.0):
        with pytest.raises(ValueError):
            design_edge_pair(corner, FS)
    with pytest.raises(ValueError):
        design_edge_pair(1000.0, 0.0)


def test_band_response_grid_validation():
    """Frequencies must lie inside (0, Nyquist); the output is one row per
    band, one column per frequency."""
    with pytest.raises(ValueError):
        band_response_db(SECTIONS, np.array([0.0, 100.0]), FS)
    with pytest.raises(ValueError):
        band_response_db(SECTIONS, np.array([100.0, FS / 2.0]), FS)
    resp = band_response_db(SECTIONS, np.array([100.0, 1000.0, 7000.0]), FS)
    assert resp.shape == (7, 3)
