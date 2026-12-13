"""Compression law (soft knee, ratio slopes, reduction ceiling), NAL-R style
prescriptive gains, and the output limiter.

Static compression law per band. With level L = envelope in dB, threshold T,
knee width W, ratio R (R:1) and slope factor s = 1 - 1/R, the gain reduction is

    D(L) = 0                                  L <= T - W/2
    D(L) = s * (L - T + W/2)^2 / (2 W)        |L - T| <  W/2     (soft knee, eq. 7)
    D(L) = s * (L - T)                        L >= T + W/2

so the curve enters the knee with zero slope and leaves it with the full
1 - 1/R slope: D and dD/dL are continuous at both knee edges. The output level
is  L_out = L - D(L)  (+ the band's prescriptive gain), so in the compressed
region L_out rises 1/R dB per dB of input (the R:1 law). The reduction is then
capped at a ceiling D_max:

    D(L) <- min(D(L), D_max)

which flattens the extreme-input end back to a 1:1 slope beyond the ceiling
level (eq. 8). Above the knee the reduction rises s dB per dB, so it reaches
D_max at  L_c = T + D_max / s  (when D_max >= s W/2, i.e. the ceiling engages
at or above the knee exit; a smaller D_max engages inside the knee, at
L_c = T - W/2 + sqrt(2 W D_max / s)). Hand value checked in main.py.

NAL-R prescriptive gains (Byrne & Dillon 1986), the classic half-gain rule with
a frequency correction, used here as DESIGN SHAPE on a synthetic audiogram:

    gain(f) = x + 0.31 * HL(f) + k(f)
    x       = 0.05 * mean(HL @ 500, 1000, 2000 Hz)
    k(f)    = piecewise-linear in log2(f) through the published table
              (250:-17, 500:-8, 1k:+1, 2k:-1, 4k:-2, 6k:-2) dB, clamped outside

Output limiter (broadband, after the band sum): a max-hold envelope with an
exponential release guards peaks that are faster than the band AGC:

    pk[n] = max(|y[n]|, pk[n-1] * exp(-1/(tau_rel*fs)))     (eq. 9)
    g_inst[n] = min(1, ceiling / max(pk[n], eps))
    g[n]      = min over the past look-ahead window of g_inst   (attack edge)
                released back up with the tau_rel one-pole:
                g[n] = g[n-1] + a_rel * (g_inst_w[n] - g[n-1])  when rising

The gain multiplies audio delayed by the same look-ahead, so a transient is
reduced BEFORE it is emitted; a single-sample spike is caught exactly by the
max-hold (attack is instantaneous, only the release is smoothed).
"""

from __future__ import annotations

import numpy as np

from .envelopes import one_pole_coeff

# gain-lookup table grid: envelope levels in dB, uniform steps
ENV_DB_LO = -140.0
ENV_DB_HI = 40.0
ENV_DB_STEP = 0.05

# NAL-R (Byrne & Dillon 1986) frequency-correction table, design shape only
NALR_K_FREQS_HZ = (250.0, 500.0, 1000.0, 2000.0, 4000.0, 6000.0)
NALR_K_DB = (-17.0, -8.0, 1.0, -1.0, -2.0, -2.0)
NALR_REF_FREQS_HZ = (500.0, 1000.0, 2000.0)   # the x term averages HL here


def validate_law_params(threshold_db: float, knee_width_db: float, ratio: float,
                        max_reduction_db: float) -> None:
    """Raise ValueError on a compression law that cannot be realised."""
    if not (knee_width_db >= 0.0):
        raise ValueError(f"knee width must be >= 0 dB, got {knee_width_db:g}")
    if not (ratio >= 1.0):
        raise ValueError(f"compression ratio must be >= 1, got {ratio:g}")
    if not (max_reduction_db >= 0.0):
        raise ValueError(
            f"max gain reduction must be >= 0 dB, got {max_reduction_db:g}")
    if not np.isfinite(threshold_db):
        raise ValueError(f"threshold must be finite, got {threshold_db:g}")


def gain_reduction_db(level_db, threshold_db: float, knee_width_db: float,
                      ratio: float, max_reduction_db: float) -> np.ndarray:
    """Eq. 7 + ceiling: reduction D(L) in dB for envelope level(s) L in dB."""
    validate_law_params(threshold_db, knee_width_db, ratio, max_reduction_db)
    level_db = np.asarray(level_db, dtype=float)
    slope = 1.0 - 1.0 / float(ratio)
    y = level_db - threshold_db
    half = 0.5 * float(knee_width_db)
    reduction = np.empty_like(y)
    low = y <= -half
    high = y >= half
    mid = ~(low | high)
    reduction[low] = 0.0
    reduction[high] = slope * y[high]
    if knee_width_db > 0.0:
        reduction[mid] = slope * (y[mid] + half) ** 2 / (2.0 * knee_width_db)
    else:                                   # degenerate hard knee: slope at T
        reduction[mid] = 0.0
    return np.minimum(reduction, float(max_reduction_db))


def knee_ceiling_level_db(threshold_db: float, knee_width_db: float,
                          ratio: float, max_reduction_db: float) -> float:
    """Eq. 8: input level at which the reduction ceiling saturates.

    Above the knee D rises s dB per dB, so it reaches D_max at
    L_c = T + D_max / s. When D_max < s W/2 the ceiling engages inside the
    knee instead, where the quadratic reaches D_max:
    L_c = T - W/2 + sqrt(2 W D_max / s).
    """
    validate_law_params(threshold_db, knee_width_db, ratio, max_reduction_db)
    slope = 1.0 - 1.0 / float(ratio)
    if slope <= 0.0:
        raise ValueError("ceiling level undefined for ratio 1 (no compression)")
    if float(max_reduction_db) >= slope * 0.5 * float(knee_width_db):
        return float(threshold_db + max_reduction_db / slope)
    return float(threshold_db - 0.5 * knee_width_db
                 + np.sqrt(2.0 * knee_width_db * max_reduction_db / slope))


class GainComputer:
    """Per-band static gain law as a lookup table over the envelope level.

    The table maps envelope dB -> linear gain amplitude for every band:
        gain_db(L, b) = prescriptive_db[b] - D(L)
        gain_lin      = 10^(gain_db / 20)
    so the per-sample work in the pipeline is one table index per band.
    """

    def __init__(self, prescriptive_gain_db, threshold_db: float,
                 knee_width_db: float, ratio: float, max_reduction_db: float):
        prescriptive_gain_db = np.asarray(prescriptive_gain_db, dtype=float)
        if prescriptive_gain_db.ndim != 1 or prescriptive_gain_db.size == 0:
            raise ValueError("prescriptive_gain_db must be a 1-D non-empty array")
        if not np.all(np.isfinite(prescriptive_gain_db)):
            raise ValueError("prescriptive gains must be finite")
        self.prescriptive_gain_db = prescriptive_gain_db.copy()
        self.threshold_db = float(threshold_db)
        self.knee_width_db = float(knee_width_db)
        self.ratio = float(ratio)
        self.max_reduction_db = float(max_reduction_db)
        validate_law_params(self.threshold_db, self.knee_width_db, self.ratio,
                            self.max_reduction_db)
        self.grid_db = ENV_DB_LO + np.arange(
            int(round((ENV_DB_HI - ENV_DB_LO) / ENV_DB_STEP)) + 1) * ENV_DB_STEP
        reduction = gain_reduction_db(self.grid_db, self.threshold_db,
                                      self.knee_width_db, self.ratio,
                                      self.max_reduction_db)
        # (n_bands, n_levels) linear gain table; index 0 covers silence
        self.table = 10.0 ** ((prescriptive_gain_db[:, None] - reduction[None, :])
                              / 20.0)

    def index_for_level_db(self, level_db: np.ndarray) -> np.ndarray:
        """Nearest grid index for envelope level(s) in dB (clipped to the grid)."""
        idx = (np.asarray(level_db, dtype=float) - ENV_DB_LO) / ENV_DB_STEP
        return np.clip(np.rint(idx).astype(np.int64), 0, self.grid_db.size - 1)

    def gain_amplitude(self, band_idx: int, env_level_db: np.ndarray) -> np.ndarray:
        """Linear gain samples for one band from envelope level(s) in dB."""
        if not 0 <= band_idx < self.prescriptive_gain_db.size:
            raise ValueError(f"band index {band_idx} out of range")
        return self.table[band_idx][self.index_for_level_db(env_level_db)]


def nalr_k_db(f_hz: float) -> float:
    """NAL-R frequency correction k(f): linear in log2(f) between the published
    points, clamped to the end values outside the table range."""
    f_hz = float(f_hz)
    if f_hz <= 0.0:
        raise ValueError(f"k(f) needs a positive frequency, got {f_hz:g}")
    if f_hz <= NALR_K_FREQS_HZ[0]:
        return NALR_K_DB[0]
    if f_hz >= NALR_K_FREQS_HZ[-1]:
        return NALR_K_DB[-1]
    for f_lo, f_hi, k_lo, k_hi in zip(NALR_K_FREQS_HZ, NALR_K_FREQS_HZ[1:],
                                      NALR_K_DB, NALR_K_DB[1:]):
        if f_lo <= f_hz <= f_hi:
            frac = np.log2(f_hz / f_lo) / np.log2(f_hi / f_lo)
            return float(k_lo + frac * (k_hi - k_lo))
    raise AssertionError("unreachable: f_hz inside the table range")


def nal_r_target_gain_db(audiogram_db_hl, center_freqs_hz) -> np.ndarray:
    """NAL-R target gains (dB) for one band per audiogram value / band centre.

    gain(f) = x + 0.31 * HL(f) + k(f)   with x the 0.05-weighted 3-frequency
    average of the audiogram (500/1000/2000 Hz), all design shape on a
    synthetic audiogram.
    """
    audiogram = np.asarray(audiogram_db_hl, dtype=float)
    centers = np.asarray(center_freqs_hz, dtype=float)
    if audiogram.shape != centers.shape or audiogram.size == 0:
        raise ValueError("audiogram and band centres must be equal-length, "
                         "non-empty 1-D arrays")
    if np.any(audiogram < 0.0) or np.any(audiogram > 120.0):
        raise ValueError(f"audiogram values must lie in [0, 120] dB HL, got "
                         f"{audiogram.tolist()}")
    if np.any(centers <= 0.0) or not np.all(np.isfinite(centers)):
        raise ValueError("band centres must be positive and finite")
    # x term: mean HL at the reference frequencies, weighted 0.05
    ref_idx = [int(np.argmin(np.abs(centers - f))) for f in NALR_REF_FREQS_HZ]
    x_db = 0.05 * float(np.mean(audiogram[ref_idx]))
    return np.asarray([x_db + 0.31 * hl + nalr_k_db(f)
                       for hl, f in zip(audiogram, centers)])


class OutputLimiter:
    """Broadband output limiter (eq. 9): max-hold envelope, look-ahead
    window-min for the attack edge, exponential release, unity ceiling gain.

    process() returns (y, info) with info carrying the deepest reduction and
    whether the limiter engaged (reduction > ENGAGED_MIN_DB).
    """

    ENGAGED_MIN_DB = 0.1

    def __init__(self, ceiling_dbfs: float, release_ms: float,
                 lookahead_ms: float, fs_hz: float):
        ceiling_dbfs = float(ceiling_dbfs)
        if not (-20.0 <= ceiling_dbfs <= 0.0):
            raise ValueError(
                f"limiter ceiling must lie in [-20, 0] dBFS, got {ceiling_dbfs:g}")
        self.ceiling_dbfs = ceiling_dbfs
        self.ceiling_amplitude = 10.0 ** (ceiling_dbfs / 20.0)
        self.release_ms = float(release_ms)
        self.lookahead_ms = float(lookahead_ms)
        self.fs_hz = float(fs_hz)
        if not (release_ms > 0.0):
            raise ValueError(f"limiter release must be > 0 ms, got {release_ms:g}")
        if not (0.0 <= lookahead_ms <= 10.0):
            raise ValueError(
                f"limiter look-ahead must lie in [0, 10] ms, got {lookahead_ms:g}")
        self.delay_samples = int(round(lookahead_ms * 1e-3 * fs_hz))
        self.a_release = one_pole_coeff(release_ms * 1e-3, fs_hz)

    def process(self, x: np.ndarray):
        """Limit x; returns (y, info). Causal structure: the gain for sample n
        is built from g_inst[n-L..n] (past window) and multiplies x[n-L]."""
        x = np.asarray(x, dtype=float)
        n = x.size
        delay = self.delay_samples
        # max-hold envelope with exponential release (eq. 9)
        hold = np.empty(n)
        pk = 0.0
        decay = 1.0 - self.a_release
        absx = np.abs(x)
        for i in range(n):
            v = absx[i]
            pk = v if v >= pk else pk * decay
            hold[i] = pk
        g_inst = np.minimum(1.0, self.ceiling_amplitude / np.maximum(hold, 1e-15))
        # past-window minimum of the instantaneous gain (attack anticipation)
        if delay > 0:
            padded = np.concatenate([np.full(delay, g_inst[0]), g_inst])
            windows = np.lib.stride_tricks.sliding_window_view(padded, delay + 1)
            g_w = windows.min(axis=1)
        else:
            g_w = g_inst
        # instant attack / one-pole release on the gain itself
        g = np.empty(n)
        g_prev = 1.0
        a_rel = self.a_release
        for i in range(n):
            target = g_w[i]
            if target <= g_prev:
                g_prev = target
            else:
                g_prev += a_rel * (target - g_prev)
            g[i] = g_prev
        y = np.concatenate([np.zeros(delay), x[:n - delay] if delay else x]) * g
        reduction_db = -20.0 * np.log10(np.maximum(g, 1e-15))
        info = {
            "max_reduction_db": float(reduction_db.max()) if n else 0.0,
            "engaged": bool(n and reduction_db.max() > self.ENGAGED_MIN_DB),
            "delay_samples": delay,
            "reduction_db": reduction_db,
        }
        return y, info
