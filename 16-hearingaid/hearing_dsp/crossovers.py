"""Linkwitz-Riley (2nd-order Butterworth) crossover filter bank with an exactly
flat power sum.

The bank is a binary tree of complementary two-way splits. At every split the
low-pass and high-pass are 2nd-order Butterworth sections designed at the same
corner frequency. For the analog prototypes

    |L(jW)|^2 = 1 / (1 + W^4),   |H(jW)|^2 = W^4 / (1 + W^4),   W = Omega/Wc
    =>  |L|^2 + |H|^2 = 1           (exactly, at every frequency)

and the bilinear transform maps analog and digital frequency one-to-one
(Omega = 2 fs tan(pi f / fs)), with both sections of a pair sharing the same
warped corner, so the identity carries over to the digital sections exactly:

    |LP(e^jw)|^2 + |HP(e^jw)|^2 = 1                        (eq. 1)

A band is the product of the sections along its root-to-leaf path. Because the
two children of any node are driven by the same parent signal, eq. 1 gives

    |LP*P|^2 + |HP*P|^2 = |P|^2 (|LP|^2 + |HP|^2) = |P|^2   (eq. 2)

and by induction over the tree the leaf power sum equals the input power
spectrum exactly:

    sum_b |H_b(f)|^2 = 1     for every f                   (eq. 3)

which `band_power_sum_deviation` verifies numerically (float-level, ~1e-13).
The price of the exact sum is a shallow 12 dB/oct skirt per edge, so adjacent
bands overlap: each band is only ~7-12 dB down at its neighbours' centres.
That trade (flat sum + low latency vs. rejection) is documented in the README.

Six edges (150, 300, 600, 1200, 2400, 4800) Hz at fs = 16 kHz give seven bands
(0-150, 150-300, ..., 2400-4800, 4800-8000 Hz). The tree is split at the
median edge first so no band sits more than three sections deep:

    root 1200: low {150,300,600} | high {2400,4800}
    low  split 300 -> 150; each quarter splits once more
    high split 4800 -> 2400

Paths (each band = cascade of its path sections):
    b0 0-150:     LP@1200, LP@300,  LP@150    (3 sections)
    b1 150-300:   LP@1200, LP@300,  HP@150    (3)
    b2 300-600:   LP@1200, HP@300,  LP@600    (3)
    b3 600-1200:  LP@1200, HP@300,  HP@600    (3)
    b4 1200-2400: HP@1200, LP@4800, LP@2400   (3)
    b5 2400-4800: HP@1200, LP@4800, HP@2400   (3)
    b6 4800-8k:   HP@1200, HP@4800            (2)

Everything is simulation / design shape: no hardware, no standards compliance.
"""

from __future__ import annotations

import numpy as np
from scipy import signal as sp_signal

# ----------------------------------------------------------------------------------------
# Design constants
# ----------------------------------------------------------------------------------------
BAND_EDGE_FREQS_HZ = (150.0, 300.0, 600.0, 1200.0, 2400.0, 4800.0)
CROSSOVER_ORDER = 2                # per edge: 2nd-order Butterworth = Linkwitz-Riley 2
CROSSOVER_Q = 1.0 / np.sqrt(2.0)   # Butterworth Q of each section (implicit in butter())


def validate_edges(band_edges_hz, fs_hz: float) -> None:
    """Raise ValueError unless the edges are positive, strictly increasing and
    far enough below Nyquist for a 2nd-order section to be well conditioned."""
    edges = tuple(float(e) for e in band_edges_hz)
    if len(edges) < 1:
        raise ValueError("band_edges_hz needs at least one crossover edge")
    if any(e <= 0.0 for e in edges):
        raise ValueError(f"band edges must be positive, got {edges}")
    if any(b <= a for a, b in zip(edges, edges[1:])):
        raise ValueError(f"band edges must be strictly increasing, got {edges}")
    nyquist_hz = 0.5 * float(fs_hz)
    if edges[-1] >= 0.8 * nyquist_hz:
        raise ValueError(
            f"highest edge {edges[-1]:g} Hz must stay below 0.8 x Nyquist "
            f"({0.8 * nyquist_hz:g} Hz at fs {fs_hz:g})")


def design_edge_pair(corner_hz: float, fs_hz: float):
    """One complementary two-way split: (low-pass, high-pass) 2nd-order
    Butterworth SOS at the same corner, so |LP|^2 + |HP|^2 = 1 (eq. 1).

    Returns (lp_sos, hp_sos), each shape (1, 6)."""
    corner_hz = float(corner_hz)
    if not 0.0 < corner_hz < 0.5 * fs_hz:
        raise ValueError(
            f"crossover corner {corner_hz:g} Hz outside (0, Nyquist) at fs {fs_hz:g}")
    lp = sp_signal.butter(CROSSOVER_ORDER, corner_hz, btype="lowpass",
                          fs=fs_hz, output="sos")
    hp = sp_signal.butter(CROSSOVER_ORDER, corner_hz, btype="highpass",
                          fs=fs_hz, output="sos")
    return lp, hp


def design_band_sections(band_edges_hz=BAND_EDGE_FREQS_HZ, fs_hz: float = 16000.0):
    """Crossover tree -> per-band SOS cascades (one (k, 6) array per band).

    The split order is the balanced tree described in the module docstring:
    the median edge first, then the median of each half, then the remaining
    edges, so the deepest path has ceil(log2(n_edges + 1)) sections.
    """
    edges = tuple(float(e) for e in band_edges_hz)
    validate_edges(edges, fs_hz)
    pairs = {e: design_edge_pair(e, fs_hz) for e in edges}

    # Balanced split: pick the median edge of the still-unsplit range, recurse.
    # edges[0..m-1] below the root, edges[m+1..] above; each side splits at its
    # own median, and so on. The path of band i collects the sections seen on
    # the way down.
    def split(lo: int, hi: int, path):
        """Edges lo..hi-1 remain inside the current node's passband."""
        if lo == hi:                                   # leaf: one band done
            return [tuple(path)]
        mid = (lo + hi) // 2                           # median edge of the range
        corner = edges[mid]
        lp, hp = pairs[corner]
        # low child keeps edges below the corner (LP section appended),
        # high child keeps edges above (HP section appended)
        return split(lo, mid, path + [lp]) + split(mid + 1, hi, path + [hp])

    paths = split(0, len(edges), [])
    return tuple(np.vstack(p) for p in paths)


def band_center_freqs_hz(band_edges_hz=BAND_EDGE_FREQS_HZ, fs_hz: float = 16000.0):
    """Log-spaced band centres: interior bands take the geometric mean of
    their edges; the lowest band is placed half an octave under its upper edge
    (e0/sqrt(2)) and the top band at the geometric mean with the Nyquist limit.
    """
    edges = tuple(float(e) for e in band_edges_hz)
    validate_edges(edges, fs_hz)
    nyquist_hz = 0.5 * float(fs_hz)
    centers = [edges[0] / np.sqrt(2.0)]
    centers += [float(np.sqrt(a * b)) for a, b in zip(edges, edges[1:])]
    centers.append(float(np.sqrt(edges[-1] * nyquist_hz)))
    return tuple(centers)


def band_response_db(sections, freqs_hz, fs_hz: float = 16000.0) -> np.ndarray:
    """|H_b(f)| in dB for every band (rows) over a frequency grid (columns)."""
    freqs_hz = np.atleast_1d(np.asarray(freqs_hz, dtype=float))
    if freqs_hz.size and (freqs_hz.min() <= 0.0 or freqs_hz.max() >= 0.5 * fs_hz):
        raise ValueError("frequencies must lie inside (0, Nyquist)")
    out = np.empty((len(sections), freqs_hz.size))
    for i, sos in enumerate(sections):
        _, h = sp_signal.sosfreqz(sos, worN=freqs_hz, fs=fs_hz)
        out[i] = 20.0 * np.log10(np.maximum(np.abs(h), 1e-30))
    return out


def band_power_sum_deviation(sections, freqs_hz, fs_hz: float = 16000.0) -> float:
    """max_f | sum_b |H_b(f)|^2 - 1 | - the flatness figure of eq. 3."""
    freqs_hz = np.atleast_1d(np.asarray(freqs_hz, dtype=float))
    total = np.zeros(freqs_hz.size)
    for sos in sections:
        _, h = sp_signal.sosfreqz(sos, worN=freqs_hz, fs=fs_hz)
        total += np.abs(h) ** 2
    return float(np.max(np.abs(total - 1.0)))


def band_group_delay_s(sections, f_hz: float, fs_hz: float = 16000.0) -> float:
    """Group delay of one band's cascade at f_hz, by central difference on the
    unwrapped phase:  tau = -dphi/dw  (dw in rad/sample)."""
    f_hz = float(f_hz)
    if not 0.0 < f_hz < 0.5 * fs_hz:
        raise ValueError(f"group delay needs 0 < f < Nyquist, got {f_hz:g} Hz")
    df_hz = min(2.0, 0.01 * f_hz)                  # 2 Hz (or 1% ) offset
    freqs = np.array([f_hz - df_hz, f_hz, f_hz + df_hz])
    _, h = sp_signal.sosfreqz(np.vstack(sections), worN=freqs, fs=fs_hz)
    phase = np.unwrap(np.angle(h))
    dw_rad_per_sample = 2.0 * np.pi * df_hz / fs_hz
    tau_samples = -(phase[2] - phase[0]) / (2.0 * dw_rad_per_sample)
    return float(tau_samples / fs_hz)
