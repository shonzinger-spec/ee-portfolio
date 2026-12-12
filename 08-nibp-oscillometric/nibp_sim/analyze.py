"""Envelope extraction, MOA estimation and measurement-condition logic for the NIBP engine.

The measurement follows the classic oscillometric method. The deflation segment of the cuff
trace is reduced to an envelope versus *pressure* (not time), the Maximum Oscillation
Amplitude (MOA) is its peak, and systolic (SBP) and diastolic (DBP) pressures are read at
fixed fractions of the MOA - the characteristic ratios - while MAP is the peak pressure plus
a small fitted offset:

    A(P)  = smoothed, pressure-binned oscillation envelope                       (14)
    MAP   = argmax_P A(P) + MAP_OFFSET_MMHG                                      (15)
    SBP   = highest P above the peak with A(P) = R_SBP  * A_max                  (16)
    DBP   = lowest  P below the peak with A(P) = R_DBP * A_max                   (17)

The characteristic ratios are not universal constants; typical fixed values are near
R_SBP = 0.55 and R_DBP = 0.85, and this project fits them (plus the MAP offset) on a tuning
cohort with fit_characteristic_ratios and validates on a held-out cohort.

Condition detection (status flags, IEC 80601-2-30 / ISO 81060-2 in shape only):

  WEAK_PULSE    MOA below MOA_MIN_MMHG: the oscillations are too small to trust.
  MOTION        motion-artefact samples were excluded; if more than MOTION_MAX_FRACTION of
                the deflation is affected, no reading is shown.
  ARRHYTHMIA    beat intervals measured on the AC signal vary too much (irregular beats).
  HYPOTENSION   estimated MAP below HYPOTENSION_MAP_MMHG (reading still shown).
  NO_FINDING    the envelope never crosses the ratios (no reading possible).
  INSUFFICIENT_OCCLUSION  the oscillations are already large at the top of the deflation, so
                the cuff never occluded the artery: the monitor must re-inflate higher.

The engine never invents readings: any condition that undermines the envelope blanks the
result (NaN) and raises the flag instead.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import IntFlag

import numpy as np
from scipy import ndimage, optimize, signal, stats

from . import filters

# --- envelope / MOA configuration ---
BIN_STEP_MMHG = 1.0             # pressure-domain bin width
BIN_MIN_SAMPLES = 3             # unmasked samples a bin needs to be trusted
BIN_FILL_MAX_GAP = 12.0         # mmHg: interpolate across masked gaps no wider than this
SG_WINDOW_BINS = 25             # Savitzky-Golay smoothing along the pressure axis (odd);
                                # ~25 mmHg = two respiration periods, so the respiratory
                                # amplitude modulation averages out of the bin curve
SG_POLYORDER = 3
MOA_MIN_MMHG = 0.35             # below this peak amplitude the pulse is too weak to read
RATIO_SBP_DEFAULT = 0.55        # typical fixed characteristic ratios (see module docstring)
RATIO_DBP_DEFAULT = 0.85
MAP_OFFSET_DEFAULT_MMHG = 0.0

# --- condition detection ---
OCCLUSION_MEDIAN_MMHG = 0.30    # envelope median in the first seconds of deflation above
                                # this = the artery was never occluded (re-inflate needed)
OCCLUSION_WINDOW_S = 2.0
OCCLUSION_MAX_EARLY_EXCLUDED = 0.10   # skip the occlusion test when early motion exceeds this
MOTION_MAX_FRACTION = 0.35      # excluded fraction of the deflation beyond which no reading
ARRHYTHMIA_INDEX_LIMIT = 0.15   # share of beat intervals deviating > 30 % from the median
ARRHYTHMIA_INTERVAL_FRAC = 0.30
HYPOTENSION_MAP_MMHG = 60.0
PEAK_PROMINENCE_FRAC = 0.35     # beat-peak prominence, fraction of a beat height (AC/envelope)
MIN_PEAK_DISTANCE_S = 0.45      # 133 bpm; also merges double peaks closer than a beat
BEAT_WINDOW_MMHG = 25.0         # beats are detected within this pressure distance of the MOA
                                # peak (the well-coupled middle of the deflation)
BEAT_MIN_ENVELOPE_FRAC = 0.35   # envelope floor of the beat normalisation


class Status(IntFlag):
    """Measurement status flags (bitmask; several can be set at once)."""

    OK = 0
    WEAK_PULSE = 1
    MOTION = 2
    ARRHYTHMIA = 4
    HYPOTENSION = 8
    LEAK = 16
    KINKED_HOSE = 32
    OVERPRESSURE = 64
    TIMEOUT = 64 * 2
    REINFLATED = 64 * 4
    NO_FINDING = 64 * 8
    INSUFFICIENT_OCCLUSION = 64 * 16


@dataclass(frozen=True)
class CharacteristicRatios:
    """The three fitted constants of the oscillometric method (equations 15-17)."""

    ratio_sbp: float = RATIO_SBP_DEFAULT
    ratio_dbp: float = RATIO_DBP_DEFAULT
    map_offset_mmhg: float = MAP_OFFSET_DEFAULT_MMHG

    def __post_init__(self):
        if not 0.0 < self.ratio_sbp < 1.0 or not 0.0 < self.ratio_dbp < 1.0:
            raise ValueError("characteristic ratios must lie in (0, 1)")
        if not -20.0 <= self.map_offset_mmhg <= 20.0:
            raise ValueError("MAP offset outside +/- 20 mmHg")


@dataclass
class NibpResult:
    """One measurement: readings (NaN = not shown), flags, quality figures and the envelope."""

    sbp_mmhg: float = float("nan")
    map_mmhg: float = float("nan")
    dbp_mmhg: float = float("nan")
    status: Status = Status.OK
    moa_mmhg: float = float("nan")
    peak_pressure_mmhg: float = float("nan")
    excluded_fraction: float = 0.0
    n_beats: int = 0
    deflation_rate_mmhg_s: float = float("nan")
    bin_pressure_mmhg: np.ndarray = field(default_factory=lambda: np.empty(0))
    bin_envelope_mmhg: np.ndarray = field(default_factory=lambda: np.empty(0))
    beat_intervals_s: np.ndarray = field(default_factory=lambda: np.empty(0))
    duration_s: float = 0.0
    max_pressure_mmhg: float = float("nan")
    n_inflations: int = 1
    traces: list = field(default_factory=list)      # recorded Trace objects (monitor.py)
    events: list = field(default_factory=list)      # (time_s, code, detail) log entries

    @property
    def has_reading(self) -> bool:
        return bool(np.isfinite(self.sbp_mmhg) and np.isfinite(self.map_mmhg) and np.isfinite(self.dbp_mmhg))


def pressure_bin_envelope(envelope_mmhg: np.ndarray, pressure_mmhg: np.ndarray,
                          excluded: np.ndarray | None = None,
                          p_lo_mmhg: float = 25.0, p_hi_mmhg: float = 235.0):
    """Re-express the envelope against pressure, equation (14).

    Samples are pooled into BIN_STEP_MMHG pressure bins; each trusted bin takes the median of
    its unmasked samples (robust against residual noise and beat-phase ripple). Bins whose
    unmasked samples disagree too widely (inter-quartile spread, motion residue) are dropped.
    Dropped and under-populated bins are linearly interpolated across gaps up to
    BIN_FILL_MAX_GAP; the returned fill mask marks every bin that was filled rather than
    measured.
    """
    envelope_mmhg = np.asarray(envelope_mmhg, dtype=float)
    pressure_mmhg = np.asarray(pressure_mmhg, dtype=float)
    if envelope_mmhg.shape != pressure_mmhg.shape:
        raise ValueError("envelope and pressure must have the same shape")
    if excluded is None:
        excluded = np.zeros(pressure_mmhg.shape, dtype=bool)
    excluded = np.asarray(excluded, dtype=bool)
    edges = np.arange(p_lo_mmhg, p_hi_mmhg + BIN_STEP_MMHG, BIN_STEP_MMHG)
    centers = 0.5 * (edges[:-1] + edges[1:])
    use = (~excluded) & (pressure_mmhg >= p_lo_mmhg) & (pressure_mmhg <= p_hi_mmhg)
    binned = np.full(centers.size, np.nan)
    if use.any():
        idx = np.clip(np.digitize(pressure_mmhg[use], edges) - 1, 0, centers.size - 1)
        counts = np.bincount(idx, minlength=centers.size)
        medians = stats.binned_statistic(pressure_mmhg[use], envelope_mmhg[use],
                                         statistic="median", bins=edges)[0]
        q75 = stats.binned_statistic(pressure_mmhg[use], envelope_mmhg[use],
                                     statistic=lambda x: np.percentile(x, 75) if x.size else np.nan,
                                     bins=edges)[0]
        q25 = stats.binned_statistic(pressure_mmhg[use], envelope_mmhg[use],
                                     statistic=lambda x: np.percentile(x, 25) if x.size else np.nan,
                                     bins=edges)[0]
        populated = counts >= BIN_MIN_SAMPLES
        iqr = np.where(np.isfinite(q75) & np.isfinite(q25), q75 - q25, np.inf)
        # drop bins whose samples disagree wildly (half-masked motion residue)
        trusted = populated & (iqr <= np.maximum(0.35 * np.maximum(np.nan_to_num(medians), 0.05), 0.25))
        binned[trusted] = medians[trusted]
    trusted = np.isfinite(binned)
    filled_mask = np.zeros(centers.size, dtype=bool)
    if trusted.any():
        # smoothing support: linear interpolation across every gap (marked), so the
        # Savitzky-Golay filter has contiguous data even around masked stretches
        good_idx = np.flatnonzero(trusted)
        support = np.interp(centers, centers[good_idx], binned[good_idx])
        if support.size >= SG_WINDOW_BINS:
            support = signal.savgol_filter(support, SG_WINDOW_BINS, SG_POLYORDER, mode="interp")
        filled = np.array(support, dtype=float)
        # interior gaps wider than BIN_FILL_MAX_GAP go back to NaN: the MOA walk must not
        # invent envelope shape across a long masked stretch
        wide = centers[good_idx[1:]] - centers[good_idx[:-1]] > BIN_FILL_MAX_GAP
        for a, b in zip(good_idx[:-1][wide], good_idx[1:][wide]):
            filled[(centers > centers[a]) & (centers < centers[b])] = np.nan
        filled_mask = np.isfinite(filled) & ~trusted
        binned = filled
    return centers, binned, filled_mask


def find_moa(bin_pressure_mmhg: np.ndarray, bin_envelope_mmhg: np.ndarray):
    """Locate the envelope peak (MOA), equations (14)-(15), with parabolic refinement.

    Returns (peak_pressure_mmhg, moa_mmhg, peak_index). Raises ValueError on an empty curve.
    """
    bin_pressure_mmhg = np.asarray(bin_pressure_mmhg, dtype=float)
    bin_envelope_mmhg = np.asarray(bin_envelope_mmhg, dtype=float)
    if bin_pressure_mmhg.size == 0 or not np.isfinite(bin_envelope_mmhg).any():
        raise ValueError("MOA needs a non-empty envelope")
    finite = np.isfinite(bin_envelope_mmhg)
    imax = int(np.argmax(np.where(finite, bin_envelope_mmhg, -np.inf)))
    peak_p = float(bin_pressure_mmhg[imax])
    moa = float(bin_envelope_mmhg[imax])
    if 0 < imax < bin_pressure_mmhg.size - 1:
        a0, a1, a2 = bin_envelope_mmhg[imax - 1], bin_envelope_mmhg[imax], bin_envelope_mmhg[imax + 1]
        denom = a0 - 2.0 * a1 + a2
        if np.isfinite(denom) and denom < 0:
            step = float(np.median(np.diff(bin_pressure_mmhg)))
            peak_p += 0.5 * (a0 - a2) / denom * step
    return peak_p, moa, imax


def ratio_crossings(bin_pressure_mmhg: np.ndarray, bin_envelope_mmhg: np.ndarray, peak_index: int,
                    ratio_sbp: float, ratio_dbp: float):
    """Walk the envelope from the peak to the characteristic-ratio points, equations (16)-(17).

    Returns (sbp_mmhg, dbp_mmhg); either is NaN when the envelope never falls to the ratio.
    """
    bin_pressure_mmhg = np.asarray(bin_pressure_mmhg, dtype=float)
    bin_envelope_mmhg = np.asarray(bin_envelope_mmhg, dtype=float)
    target_sbp = ratio_sbp * bin_envelope_mmhg[peak_index]
    target_dbp = ratio_dbp * bin_envelope_mmhg[peak_index]

    def walk(direction: int, target: float) -> float:
        j = peak_index
        while 0 <= j + direction < bin_pressure_mmhg.size:
            nxt = j + direction
            a_j, a_n = bin_envelope_mmhg[j], bin_envelope_mmhg[nxt]
            if np.isfinite(a_j) and np.isfinite(a_n) and a_j >= target > a_n:
                frac = (a_j - target) / (a_j - a_n)
                return float(bin_pressure_mmhg[j] + frac * (bin_pressure_mmhg[nxt] - bin_pressure_mmhg[j]))
            j = nxt
        return float("nan")

    return walk(+1, target_sbp), walk(-1, target_dbp)


def apply_characteristic_ratios(bin_pressure_mmhg: np.ndarray, bin_envelope_mmhg: np.ndarray,
                                ratios: CharacteristicRatios):
    """Full equation (14)-(17) block: MOA peak + offset -> MAP, ratio walks -> SBP and DBP."""
    peak_p, moa, imax = find_moa(bin_pressure_mmhg, bin_envelope_mmhg)
    sbp, dbp = ratio_crossings(bin_pressure_mmhg, bin_envelope_mmhg, imax,
                               ratios.ratio_sbp, ratios.ratio_dbp)
    return sbp, peak_p + ratios.map_offset_mmhg, dbp, peak_p, moa, imax


def beat_intervals_s(ac_mmhg: np.ndarray, envelope_mmhg: np.ndarray, pressure_mmhg: np.ndarray,
                     fs_hz: float, peak_pressure_mmhg: float) -> np.ndarray:
    """RR intervals measured on the AC signal (no ground truth used).

    Beats are detected only inside BEAT_WINDOW_MMHG of the MOA peak pressure: there the cuff
    couples well to the artery everywhere (the amplitude does not decay toward the pressure
    ends, whose decaying beats would either drown in noise or flicker in and out of any
    amplitude-based valid region). The AC is normalised by the smoothed envelope so beats have
    uniform height, and peaks within 1 s of the window edge are dropped (a beat cut in half by
    the window edge reads as two). Returns intervals in seconds (empty if fewer than three).
    """
    ac_mmhg = np.asarray(ac_mmhg, dtype=float)
    envelope_mmhg = np.asarray(envelope_mmhg, dtype=float)
    pressure_mmhg = np.asarray(pressure_mmhg, dtype=float)
    if ac_mmhg.size < 3 or ac_mmhg.shape != envelope_mmhg.shape:
        return np.empty(0)
    env_max = float(np.nanmax(envelope_mmhg))
    if not np.isfinite(env_max) or env_max <= 0 or not np.isfinite(peak_pressure_mmhg):
        return np.empty(0)
    floor = max(BEAT_MIN_ENVELOPE_FRAC * env_max, 1e-6)
    valid = np.abs(pressure_mmhg - peak_pressure_mmhg) < BEAT_WINDOW_MMHG
    # divisor: a 1-s moving average of the envelope - smoother than the envelope itself, whose
    # beat-frequency ripple would otherwise split the normalised peaks in two
    win = max(int(round(1.0 * fs_hz)) // 2 * 2 + 1, 3)
    divisor = ndimage.uniform_filter1d(envelope_mmhg, size=win, mode="nearest")
    normalised = np.where(valid, ac_mmhg / np.maximum(divisor, floor), 0.0)
    peaks, _ = signal.find_peaks(normalised, distance=int(MIN_PEAK_DISTANCE_S * fs_hz),
                                 prominence=PEAK_PROMINENCE_FRAC)
    if peaks.size and valid.any() and not valid.all():
        eroded = ndimage.binary_erosion(valid, np.ones(int(round(1.0 * fs_hz)) * 2 + 1))
        edges = valid ^ eroded
        peaks = peaks[~edges[peaks]]
    if peaks.size < 3:
        return np.empty(0)
    return np.diff(peaks) / fs_hz


def irregularity_index(intervals_s: np.ndarray) -> float:
    """Share of beat intervals deviating more than ARRHYTHMIA_INTERVAL_FRAC from the median."""
    intervals_s = np.asarray(intervals_s, dtype=float)
    if intervals_s.size == 0:
        return 0.0
    median = float(np.median(intervals_s))
    if median <= 0:
        return 0.0
    deviation = np.abs(intervals_s - median) > ARRHYTHMIA_INTERVAL_FRAC * median
    return float(np.mean(deviation))


def fit_characteristic_ratios(results: list, sbp_true: np.ndarray, dbp_true: np.ndarray,
                              ratio_grid_step: float = 0.005):
    """Fit (R_SBP, R_DBP, MAP offset) on a tuning cohort by least squares.

    Each result must carry its pressure-domain envelope (bin_pressure_mmhg, bin_envelope_mmhg).
    For every subject the crossing pressure is pre-tabulated over a fine ratio grid (the
    crossing is a monotone function of the ratio, so interpolation between grid points is
    exact to the grid step); the least-squares loss over the three readings is then cheap and
    a coarse grid seeds a Nelder-Mead refine. Candidates that leave any subject without a
    crossing are penalised.
    """
    sbp_true = np.asarray(sbp_true, dtype=float)
    dbp_true = np.asarray(dbp_true, dtype=float)
    if not (len(results) == sbp_true.size == dbp_true.size) or sbp_true.size < 5:
        raise ValueError("fit needs matching arrays of at least five subjects")
    map_true = dbp_true + (sbp_true - dbp_true) / 3.0
    grid = np.arange(0.30, 0.95 + ratio_grid_step / 2, ratio_grid_step)
    p_sbp_tab = np.empty((sbp_true.size, grid.size))
    p_dbp_tab = np.empty((sbp_true.size, grid.size))
    peaks = np.empty(sbp_true.size)
    for i, res in enumerate(results):
        p = np.asarray(res.bin_pressure_mmhg, dtype=float)
        a = np.asarray(res.bin_envelope_mmhg, dtype=float)
        if p.size == 0 or not np.isfinite(a).any():
            raise ValueError("fit results must carry a pressure-binned envelope")
        peak_p, _, imax = find_moa(p, a)
        peaks[i] = peak_p
        for gi, r in enumerate(grid):
            p_sbp_tab[i, gi] = ratio_crossings(p, a, imax, r, r)[0]
            p_dbp_tab[i, gi] = ratio_crossings(p, a, imax, r, r)[1]

    def crossing(tab, r):
        if r < grid[0] or r > grid[-1]:
            return np.full(tab.shape[0], np.nan)
        return np.array([np.interp(r, grid, row) for row in tab])

    def loss(x) -> float:
        r_sbp, r_dbp, offset = x
        if not (0.30 <= r_sbp <= 0.95 and 0.30 <= r_dbp <= 0.95):
            return 1e12
        es = crossing(p_sbp_tab, r_sbp) - sbp_true
        ed = crossing(p_dbp_tab, r_dbp) - dbp_true
        em = peaks + offset - map_true
        if np.isnan(es).any() or np.isnan(ed).any():
            return 1e12
        return float(np.mean(es**2) + np.mean(ed**2) + np.mean(em**2))

    best_x, best_val = None, np.inf
    for r_sbp0 in np.arange(0.40, 0.80, 0.05):
        for r_dbp0 in np.arange(0.50, 0.95, 0.05):
            val = loss((r_sbp0, r_dbp0, 0.0))
            if val < best_val:
                best_x, best_val = np.array([r_sbp0, r_dbp0, 0.0]), val
    res = optimize.minimize(loss, x0=best_x, method="Nelder-Mead",
                            options=dict(xatol=1e-4, fatol=1e-7, maxiter=800))
    r_sbp, r_dbp, offset = (float(v) for v in res.x)
    return CharacteristicRatios(r_sbp, r_dbp, offset), float(np.sqrt(max(loss(res.x), 0.0) / 3.0))


def measure_deflation(envelope_mmhg: np.ndarray, pressure_mmhg: np.ndarray, fs_hz: float,
                      deflation_mask: np.ndarray, ratios: CharacteristicRatios) -> NibpResult:
    """Analyse one deflation segment into a NibpResult (readings, flags, quality, envelope).

    envelope_mmhg / pressure_mmhg cover the whole cycle (filters need leading context); the
    boolean deflation_mask selects the analysed samples.
    """
    envelope_mmhg = np.asarray(envelope_mmhg, dtype=float)
    pressure_mmhg = np.asarray(pressure_mmhg, dtype=float)
    deflation_mask = np.asarray(deflation_mask, dtype=bool)
    result = NibpResult()
    seg_env = envelope_mmhg[deflation_mask]
    seg_p = pressure_mmhg[deflation_mask]
    if seg_env.size < 30:
        result.status |= Status.NO_FINDING
        return result

    ac = filters.ac_signal_mmhg(pressure_mmhg, fs_hz)
    mask = filters.motion_mask(ac, fs_hz)
    excluded = mask[deflation_mask]
    result.excluded_fraction = float(np.mean(excluded))
    if result.excluded_fraction > 0.02:
        result.status |= Status.MOTION   # artefact excluded; the reading may still be shown

    bin_p, bin_a, _ = pressure_bin_envelope(seg_env, seg_p, excluded)
    result.bin_pressure_mmhg, result.bin_envelope_mmhg = bin_p, bin_a

    finite = np.isfinite(bin_a)
    if not finite.any():
        result.status |= Status.MOTION
        return result
    peak_p, moa, _ = find_moa(bin_p, bin_a)
    result.peak_pressure_mmhg, result.moa_mmhg = peak_p, moa

    intervals = beat_intervals_s(ac[deflation_mask], envelope_mmhg[deflation_mask], seg_p,
                                 fs_hz, peak_p)
    result.n_beats = int(intervals.size + 1)
    result.beat_intervals_s = intervals
    if intervals.size and irregularity_index(intervals) > ARRHYTHMIA_INDEX_LIMIT:
        result.status |= Status.ARRHYTHMIA

    if deflation_mask.sum() > 10:
        # deflation rate from a least-squares pressure slope (robust to sensor quantisation)
        t_seg = np.flatnonzero(deflation_mask) / fs_hz
        slope = float(np.polyfit(t_seg, seg_p, 1)[0])
        result.deflation_rate_mmhg_s = -slope

    if result.excluded_fraction > MOTION_MAX_FRACTION:
        result.status |= Status.MOTION
        return result
    if moa < MOA_MIN_MMHG:
        result.status |= Status.WEAK_PULSE
        return result

    sbp, map_est, dbp, _, _, _ = apply_characteristic_ratios(bin_p, bin_a, ratios)
    if not (np.isfinite(sbp) and np.isfinite(map_est) and np.isfinite(dbp)):
        result.status |= Status.NO_FINDING
        return result
    if map_est < HYPOTENSION_MAP_MMHG:
        result.status |= Status.HYPOTENSION
    result.sbp_mmhg, result.map_mmhg, result.dbp_mmhg = sbp, map_est, dbp
    return result


def occlusion_insufficient(envelope_mmhg: np.ndarray, pressure_mmhg: np.ndarray, fs_hz: float,
                           deflation_mask: np.ndarray, excluded: np.ndarray | None = None) -> bool:
    """True when the oscillations are already strong at the top of the deflation.

    A cuff that occluded the artery shows almost nothing for the first OCCLUSION_WINDOW_S of
    deflation (the artery is collapsed). Large early oscillations mean the inflation target
    never exceeded the systolic pressure by the occlusion margin: the monitor must re-inflate.
    The check is skipped when the early window is itself motion-contaminated (the median would
    say "not occluded" because of the artefact, not the artery).
    """
    deflation_mask = np.asarray(deflation_mask, dtype=bool)
    seg_env = np.asarray(envelope_mmhg, dtype=float)[deflation_mask]
    if seg_env.size == 0:
        return False
    n_early = max(int(OCCLUSION_WINDOW_S * fs_hz), 1)
    early = seg_env[:n_early]
    if excluded is not None:
        early_excluded = np.asarray(excluded, dtype=bool)[deflation_mask][:n_early]
        if float(np.mean(early_excluded)) > OCCLUSION_MAX_EARLY_EXCLUDED:
            return False
    return bool(np.median(early) > OCCLUSION_MEDIAN_MMHG)
