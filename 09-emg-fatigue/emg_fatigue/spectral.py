"""Short-time Fourier transform and the spectral fatigue features (MNF, MDF).

STFT. Each channel is cut into Hann windows of STFT_WINDOW_S with 50 % overlap and a
zero-padded FFT of STFT_NFFT points:

    X_m(f) = sum_n x[n + m H] * w(n) * exp(-2 pi i f n / fs),   H = hop,                (21)
    P_m(f) = |X_m(f)|^2                                                                  (22)

with w(n) the periodic Hann window, w(n) = 0.5 (1 - cos(2 pi n / N)).

Mean frequency (spectral first moment) and median frequency inside the analysis band
B = [BAND_LO, BAND_HI]:

    MNF_m = sum_{f in B} f P_m(f) / sum_{f in B} P_m(f)                                  (23)
    MDF_m = min { f in B : sum_{f' <= f} P_m(f') >= 0.5 sum_{f in B} P_m(f) }            (24)

MDF is read by linear interpolation on the cumulative-power curve, so it lands between
bins rather than snapping to the bin grid. Both are computed on the window's power
spectrum restricted to the band: out-of-band noise (movement artefact below 20 Hz,
amplifier tail above 400 Hz) must not pull the moments.

For a propagating MUAP whose temporal shape is a fixed profile traversed at conduction
velocity v, every temporal feature scales with 1/v and therefore MNF and MDF of the MUAP
scale with v exactly (synth.py equation 14); the pool-level downward drift of MNF/MDF over
a sustained contraction is the established spectral signature of muscle fatigue.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy import signal

STFT_WINDOW_S = 0.512            # Hann window: ~0.5 s, MNF noise vs time resolution
STFT_HOP_S = 0.256               # 50 % overlap
STFT_NFFT = 2048                 # zero-padded: 0.49 Hz bin spacing at fs = 1 kHz
BAND_LO_HZ = 20.0                # analysis band for the moments (inside the EMG band)
BAND_HI_HZ = 400.0


@dataclass(frozen=True)
class SpectralConfig:
    """STFT geometry; validated on construction (ValueError on nonsense)."""

    window_s: float = STFT_WINDOW_S
    hop_s: float = STFT_HOP_S
    nfft: int = STFT_NFFT
    band_hz: tuple[float, float] = (BAND_LO_HZ, BAND_HI_HZ)

    def __post_init__(self):
        if not 0.02 <= self.window_s <= 4.0:
            raise ValueError("STFT window outside 0.02-4 s")
        if not 0.01 <= self.hop_s <= self.window_s:
            raise ValueError("hop must lie in (0, window]")
        if self.nfft < 64 or self.nfft & (self.nfft - 1):
            raise ValueError("nfft must be a power of two of at least 64")
        if not 0.0 < self.band_hz[0] < self.band_hz[1]:
            raise ValueError("analysis band must satisfy 0 < lo < hi")


def spectral_moments(psd: np.ndarray, freqs_hz: np.ndarray,
                     band_hz: tuple[float, float]) -> tuple[float, float]:
    """MNF and MDF of one power spectrum inside the band, equations (23)-(24).

    Raises ValueError when the band holds no power (a silent or saturated channel cannot
    support a reading and must fail loudly here, not silently return 0).
    """
    psd = np.asarray(psd, dtype=float)
    freqs_hz = np.asarray(freqs_hz, dtype=float)
    if psd.shape != freqs_hz.shape or psd.size < 2:
        raise ValueError("psd and freqs must be same-shape arrays of at least 2 bins")
    band = (freqs_hz >= band_hz[0]) & (freqs_hz <= band_hz[1])
    if not band.any():
        raise ValueError("no frequency bins inside the analysis band")
    p_band = psd[band]
    f_band = freqs_hz[band]
    total = float(np.sum(p_band))
    if not np.isfinite(total) or total <= 0.0:
        raise ValueError("analysis band holds no power")
    mnf = float(np.sum(f_band * p_band) / total)
    cumulative = np.cumsum(p_band) / total
    i_mdf = int(np.searchsorted(cumulative, 0.5))
    if i_mdf <= 0:
        mdf = float(f_band[0])
    elif i_mdf >= f_band.size:
        mdf = float(f_band[-1])
    else:
        c_hi, c_lo = cumulative[i_mdf], cumulative[i_mdf - 1]
        frac = (0.5 - c_lo) / max(c_hi - c_lo, 1e-15)
        mdf = float(f_band[i_mdf - 1] + frac * (f_band[i_mdf] - f_band[i_mdf - 1]))
    return mnf, mdf


def _frame_signal(x_uv: np.ndarray, fs_hz: float, config: SpectralConfig):
    """Cut a signal into Hann windows on the STFT grid: window m starts at m * hop.

    Framing is explicit (no zero-padded boundary extension) so that every derived
    per-window quantity - MNF, MDF, RMS - shares exactly the same window grid, with
    window centres at t_m = (m * hop + nper / 2) / fs.
    """
    x_uv = np.asarray(x_uv, dtype=float)
    nper = int(round(config.window_s * fs_hz))
    hop = int(round(config.hop_s * fs_hz))
    if x_uv.size < nper:
        raise ValueError(f"signal shorter than one STFT window ({config.window_s:g} s)")
    if hop < 1 or hop > nper:
        raise ValueError("hop must be between 1 sample and the window length")
    n_win = 1 + (x_uv.size - nper) // hop
    window = signal.windows.hann(nper, sym=False)
    frames = np.lib.stride_tricks.sliding_window_view(x_uv, nper)[::hop][:n_win]
    times = (np.arange(n_win) * hop + nper / 2) / fs_hz
    return times, frames * window[None, :], nper, hop


def stft_psd(x_uv: np.ndarray, fs_hz: float, config: SpectralConfig):
    """STFT power spectra of one channel, equations (21)-(22).

    Returns (times_s, freqs_hz, psd) with psd shaped (n_freq, n_windows); times are the
    window centres on the shared framing grid.
    """
    times, framed, _nper, _hop = _frame_signal(x_uv, fs_hz, config)
    spectrum = np.fft.rfft(framed, n=config.nfft, axis=1)
    freqs = np.fft.rfftfreq(config.nfft, 1.0 / fs_hz)
    return times, freqs, (np.abs(spectrum) ** 2).T


def window_mnf_mdf(x_uv: np.ndarray, fs_hz: float, config: SpectralConfig):
    """Per-window MNF and MDF trajectories of one channel, equations (23)-(24).

    Returns (times_s, mnf_hz, mdf_hz); each entry computed from that window's in-band power.
    """
    times, freqs, psd = stft_psd(x_uv, fs_hz, config)
    n_win = psd.shape[1]
    mnf = np.empty(n_win)
    mdf = np.empty(n_win)
    for m in range(n_win):
        mnf[m], mdf[m] = spectral_moments(psd[:, m], freqs, config.band_hz)
    return times, mnf, mdf


def window_rms_uv(x_pre_uv: np.ndarray, fs_hz: float, config: SpectralConfig):
    """Per-window RMS of a preprocessed channel on the same grid as window_mnf_mdf.

    RMS = sqrt(mean(x^2)) over each plain window span [m*hop, m*hop + nper) - same
    window centres as the STFT, no Hann taper (the amplitude marker should weight all
    samples of the span equally). Rises as MUAPs broaden with fatigue.
    """
    x_pre_uv = np.asarray(x_pre_uv, dtype=float)
    nper = int(round(config.window_s * fs_hz))
    hop = int(round(config.hop_s * fs_hz))
    if x_pre_uv.size < nper:
        raise ValueError("signal shorter than one STFT window")
    n_win = 1 + (x_pre_uv.size - nper) // hop
    times = (np.arange(n_win) * hop + nper / 2) / fs_hz
    framed = np.lib.stride_tricks.sliding_window_view(x_pre_uv, nper)[::hop][:n_win]
    return times, np.sqrt(np.mean(framed ** 2, axis=1))


def band_power_ratio(psd: np.ndarray, freqs_hz: np.ndarray, line_hz: float,
                     guard_hz: float, background_bands: list[tuple[float, float]]) -> float:
    """Line-to-background power ratio used by the mains detector (analyze.py).

    line power = mean PSD within +/- guard_hz of line_hz; background = median PSD over the
    union of background_bands (chosen clear of the line and of the MUAP band edges).
    """
    psd = np.asarray(psd, dtype=float)
    freqs_hz = np.asarray(freqs_hz, dtype=float)
    line_band = (np.abs(freqs_hz - line_hz) <= guard_hz)
    if not line_band.any():
        raise ValueError("no bins at the mains frequency")
    line_power = float(np.mean(psd[line_band]))
    bg_mask = np.zeros(freqs_hz.shape, dtype=bool)
    for lo, hi in background_bands:
        bg_mask |= (freqs_hz >= lo) & (freqs_hz <= hi)
    if not bg_mask.any():
        raise ValueError("no background bins for the mains detector")
    background = float(np.median(psd[bg_mask]))
    return line_power / max(background, 1e-15)
