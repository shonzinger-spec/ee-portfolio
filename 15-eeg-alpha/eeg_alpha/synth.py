"""Synthetic multi-channel EEG: band oscillations, 1/f background, EOG artefacts, faults.

Per channel c the generator sums four band oscillations over a 1/f background, adds
electrode offset, EOG artefacts, interference, faults, sensor noise, and quantises:

    u_c(t) = sum_bands A_b(c) x_mix_b,c(t) x_am_b(t)  +  bg_c(t)  +  dc_c
             + eog_c(t) + line_c(t) + faults_c(t) + noise_c(t)                  (5)
    x_c    = clip(round(u_c / ADC_STEP_UV) x ADC_STEP_UV, +/- FULL_SCALE_UV)    (11)

Band oscillations (equation 5 inner terms). Each band owns K = 6 sinusoids placed
uniformly inside the band core (delta 1.0-3.6 Hz, theta 4.6-7.4, alpha 8.6-11.4,
beta 15-24), random phase, summed and normalised to unit RMS:

    w_band(t) = (1/RMS) sum_k sin(2 pi f_k t + phi_k) / K                       (6)

so mixing cannot change amplitudes. A slow 3-sine amplitude modulation,

    am_band(t) = 1 + depth x s_band(t),  s_band unit-RMS, f in 0.05-0.4 Hz      (7)

gives the waxing-waning look of real EEG. Inter-channel dependence comes from a
common source mixed into every channel (equation 8):

    x_mix_b,c(t) = sqrt(1 - kappa_b) w_own_b,c(t) + sqrt(kappa_b) w_common_b(t) (8)

with kappa 0.45 (alpha), 0.25 (theta), 0.30 (delta), 0.20 (beta); w_own and
w_common are independent unit-RMS waveforms, so the mix keeps unit RMS and the
per-channel amplitude A_b(c) sets the topography: alpha = alpha_rms_open_uv x
gain_post(c) x state(t) (state = 1 eyes-open, reactivity_ratio eyes-closed; the
Berger effect), theta = theta_rms_f_uv x theta_gain(c) x drowsy, beta and delta
global-ish per their gain profiles (physiology.py equations 2-3).

1/f background. Independent per channel, shaped in the FFT domain to a PSD
proportional to 1/f (amplitude 1/sqrt(f)) over 0.5-40 Hz and scaled to
subject.background_rms_uv:

    bg_c = IFFT(FFT(noise) x f^-0.5), renormalised to unit RMS x rms_uv         (9)

EOG artefacts. Blinks: a Poisson train (subject.blink_rate_per_min while the eyes
are open, x EYES_CLOSED_BLINK_FACTOR while closed) of gaussian transients

    blink(t) = -A exp(-(t - t0)^2 / (2 sigma^2)),  A ~ blink_amplitude_uv       (10)

(a negative, downward deflection at the front), spread to the channels with
gain_blink (physiology equation 3): full size at FP1/FP2, ~0.28 at F3/F4, ~0.08
central, ~0.02 occipital. Slow eye movements use the same spread with a ~0.5 s
sigma. Both are LOW-FREQUENCY (< ~4 Hz) energy - large in raw uV, strongly
attenuated by the 8-12 Hz alpha filter, which is exactly why the quality gate
watches the frontal envelope instead of trusting the filter (quality.py).

Faults (all optional, on top of the healthy trace): mains sinusoid at 50/60 Hz,
blink-rate multiplier (storms), dead electrodes (flatline), impedance-drift ramp
on chosen electrodes, electrode pops (step + exponential recovery), amplifier
saturation (rails pinned from a given time) and a global noise multiplier.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .physiology import (
    CHANNEL_LABELS, DROWSY_ALPHA_MULT, DROWSY_THETA_MULT, EYES_CLOSED_BLINK_FACTOR,
    OPEN_BLOCK_S, RELAX_BLOCK_S, State, Subject, blink_spread_gains, build_schedule,
    posterior_alpha_gains, schedule_state_per_sample, validate_subject,
)

# --- recording front end (equations 5, 11) ---
FS_HZ = 250.0                     # sample rate (consumer EEG class)
N_CHANNELS = len(CHANNEL_LABELS)  # 10 electrodes of the 10-20 subset
ADC_STEP_UV = 0.1                 # input-referred ADC LSB (24-bit delta-sigma)
FULL_SCALE_UV = 8000.0            # amplifier rails at +/- 8 mV
DC_OFFSET_UV = 15.0               # max electrode half-cell offset

# --- band oscillator placement (equation 6) ---
K_SINUSOIDS = 6                   # sinusoids per band waveform
BAND_CORES_HZ = {
    "delta": (1.0, 3.6),
    "theta": (4.6, 7.4),
    "alpha": (8.6, 11.4),         # inside the 8-12 passband, clear of both edges
    "beta": (15.0, 24.0),
}
COMMON_SHARE = {"delta": 0.30, "theta": 0.25, "alpha": 0.45, "beta": 0.20}   # kappa
AM_FREQ_HZ = (0.05, 0.40)         # amplitude-modulation rate of equation (7)

# --- topography gain profiles (label order = CHANNEL_LABELS) ---
_THETA_GAINS = np.array([0.60, 0.60, 1.00, 1.00, 0.80, 0.80, 0.50, 0.50, 0.35, 0.35])
_BETA_GAINS = np.array([0.30, 0.30, 0.60, 0.60, 1.00, 1.00, 0.60, 0.60, 0.40, 0.40])

# --- fault model shapes ---
BLINK_ASYMMETRY = 0.15            # blink amplitude/sigma jitter (+/-15 %)
SLOW_EYE_SIGMA_S = 0.50           # slow eye-movement half-width
POP_TAU_S = 1.0                   # electrode-pop exponential recovery constant
LINE_GAIN_JITTER = 0.10           # per-channel mains amplitude spread (+/-10 %)
DEAD_RESIDUAL_FRAC = 0.02         # a dead electrode keeps 2 % of the noise (flatline)
SATURATION_OSC_HZ = 17.0          # rail-to-rail oscillation of a saturated front end


@dataclass(frozen=True)
class Faults:
    """Fault conditions injected into a session (all default to healthy)."""

    line_freq_hz: float | None = None      # mains interference (50 or 60 Hz)
    line_amp_uv: float = 0.0
    blink_rate_mult: float = 1.0           # blink storm when >> 1
    dead_channels: tuple[int, ...] = ()    # flatline electrodes (indices)
    drift_channels: tuple[int, ...] = ()   # impedance-drift electrodes (indices)
    drift_amp_uv: float = 0.0              # ramp amplitude at the session end
    drift_start_s: float = 0.0             # ramp onset (0 = whole session)
    pop_channels: tuple[int, ...] = ()     # electrode-pop electrodes (indices)
    pop_times_s: tuple[float, ...] = ()    # pop onset times
    pop_amp_uv: float = 0.0
    saturate_channels: tuple[int, ...] = ()  # amplifier rails pinned (indices)
    saturate_from_s: float = 0.0
    noise_scale: float = 1.0               # global multiplier on the sensor noise

    def __post_init__(self):
        if self.line_freq_hz is not None:
            if self.line_freq_hz not in (50.0, 60.0):
                raise ValueError("mains frequency must be 50 or 60 Hz")
            if self.line_amp_uv <= 0.0:
                raise ValueError("line interference needs a positive amplitude")
        if self.line_freq_hz is None and self.line_amp_uv != 0.0:
            raise ValueError("line amplitude given without a mains frequency")
        if self.blink_rate_mult < 0.0:
            raise ValueError("blink rate multiplier must be >= 0")
        for name, channels in (("dead", self.dead_channels),
                               ("drift", self.drift_channels),
                               ("pop", self.pop_channels),
                               ("saturate", self.saturate_channels)):
            if any(not 0 <= c < N_CHANNELS for c in channels):
                raise ValueError(f"{name} channel index out of range")
        if self.drift_channels and self.drift_amp_uv <= 0.0:
            raise ValueError("drift channels need a positive ramp amplitude")
        if self.drift_amp_uv > 0.0 and not self.drift_channels:
            raise ValueError("drift amplitude given without drift channels")
        if self.drift_start_s < 0.0:
            raise ValueError("drift start must be >= 0")
        if bool(self.pop_channels) != bool(self.pop_times_s):
            raise ValueError("pop times and pop channels must be given together")
        if self.pop_channels and self.pop_amp_uv <= 0.0:
            raise ValueError("pops need a positive amplitude")
        if any(t < 0.0 for t in self.pop_times_s):
            raise ValueError("pop times must be >= 0")
        if self.saturate_channels and self.saturate_from_s < 0.0:
            raise ValueError("saturation start must be >= 0")
        if self.noise_scale <= 0.0:
            raise ValueError("noise scale must be positive")


@dataclass(frozen=True)
class Recording:
    """One simulated session: (n_samples, n_channels) uV plus ground truth.

    true_state carries the offline State labels (eyes-open / relax) per sample;
    the real-time engine never receives it - it exists for detection and
    false-alarm accounting in metrics.py.
    """

    data_uv: np.ndarray
    fs_hz: float
    duration_s: float
    channel_labels: tuple[str, ...]
    true_state: np.ndarray
    drowsy: bool
    seed: int

    @property
    def n_samples(self) -> int:
        return self.data_uv.shape[0]

    @property
    def n_channels(self) -> int:
        return self.data_uv.shape[1]


def unit_rms_band_wave(rng: np.random.Generator, t_s: np.ndarray,
                       core_hz: tuple[float, float]) -> np.ndarray:
    """Equation (6): K sinusoids in the band core, normalised to unit RMS."""
    freqs = rng.uniform(core_hz[0], core_hz[1], K_SINUSOIDS)
    phases = rng.uniform(0.0, 2.0 * np.pi, K_SINUSOIDS)
    wave = np.sum(np.sin(2.0 * np.pi * np.outer(freqs, t_s)
                         + phases[:, None]), axis=0) / K_SINUSOIDS
    rms = float(np.sqrt(np.mean(wave ** 2)))
    return wave / max(rms, 1e-12)


def slow_amplitude_modulation(rng: np.random.Generator, t_s: np.ndarray,
                              depth: float) -> np.ndarray:
    """Equation (7): 1 + depth x s(t), s a unit-RMS sum of 3 slow sinusoids."""
    freqs = rng.uniform(AM_FREQ_HZ[0], AM_FREQ_HZ[1], 3)
    phases = rng.uniform(0.0, 2.0 * np.pi, 3)
    slow = np.sum(np.sin(2.0 * np.pi * np.outer(freqs, t_s)
                         + phases[:, None]), axis=0) / 3.0
    rms = float(np.sqrt(np.mean(slow ** 2)))
    return 1.0 + depth * slow / max(rms, 1e-12)


def background_noise_uv(rng: np.random.Generator, n_samples: int, fs_hz: float,
                        rms_uv: float) -> np.ndarray:
    """Equation (9): 1/f background (PSD proportional to 1/f), scaled to rms_uv.

    Shaped in the FFT domain: white noise multiplied by f^-0.5 in amplitude over
    0.5-40 Hz (DC bin zeroed), then renormalised - the measured log-log PSD slope
    the P01 check verifies is -1.
    """
    white = rng.normal(0.0, 1.0, n_samples)
    spectrum = np.fft.rfft(white)
    freqs = np.fft.rfftfreq(n_samples, d=1.0 / fs_hz)
    shape = np.ones_like(freqs)
    band = (freqs >= 0.5) & (freqs <= 40.0)
    shape[band] = freqs[band] ** -0.5
    shape[~band] = 0.0
    shaped = np.fft.irfft(spectrum * shape, n=n_samples)
    rms = float(np.sqrt(np.mean(shaped ** 2)))
    return shaped / max(rms, 1e-12) * rms_uv


def _poisson_times(rng: np.random.Generator, rate_per_min: float,
                   duration_s: float) -> np.ndarray:
    """Poisson event times (exponential inter-arrival); empty at rate 0."""
    if rate_per_min <= 0.0:
        return np.empty(0)
    times: list[float] = []
    t = float(rng.exponential(60.0 / rate_per_min))
    while t < duration_s:
        times.append(t)
        t += float(rng.exponential(60.0 / rate_per_min))
    return np.array(times)


def _gaussian_train(t_s: np.ndarray, times: np.ndarray, amps_uv: np.ndarray,
                    sigmas_s: np.ndarray) -> np.ndarray:
    """Sum of negative gaussian transients (equation 10), one row per event."""
    wave = np.zeros_like(t_s)
    for t0, amp, sigma in zip(times, amps_uv, sigmas_s):
        wave -= amp * np.exp(-0.5 * ((t_s - t0) / sigma) ** 2)
    return wave


def generate_session(subject: Subject, duration_s: float, seed: int,
                     faults: Faults | None = None, *,
                     open_block_s: float = OPEN_BLOCK_S,
                     relax_block_s: float = RELAX_BLOCK_S,
                     start_open: bool = True, drowsy: bool = False,
                     fs_hz: float = FS_HZ) -> Recording:
    """One synthetic session (equations 5-11): everything the front end would see.

    The subject's amplitudes set the band topography; the schedule sets the
    eyes-open / eyes-closed alpha factor (Berger effect); faults add artefacts
    and hardware conditions on top. Fully determined by (subject, duration,
    seed, faults, schedule, drowsy) - the same call reproduces the recording
    bit-for-bit (P06).
    """
    subject = validate_subject(subject)
    faults = faults if faults is not None else Faults()
    if not 125.0 <= fs_hz <= 1000.0:
        raise ValueError("sample rate outside 125-1000 Hz")
    if not 2.0 <= duration_s <= 600.0:
        raise ValueError("duration outside 2-600 s")
    rng = np.random.default_rng(seed)
    n = int(round(duration_s * fs_hz))
    t_s = np.arange(n) / fs_hz
    schedule = build_schedule(duration_s, open_block_s, relax_block_s, start_open)
    true_state = schedule_state_per_sample(schedule, duration_s, fs_hz)
    gains_post = posterior_alpha_gains()
    gains_blink = blink_spread_gains()

    # --- band oscillations (equations 5-8) ---
    theta_mult = DROWSY_THETA_MULT if drowsy else 1.0
    alpha_mult = DROWSY_ALPHA_MULT if drowsy else 1.0
    state_mult = np.where(true_state == int(State.RELAX), subject.reactivity_ratio,
                          1.0)
    amplitude = np.zeros((n, N_CHANNELS))
    for band, core in BAND_CORES_HZ.items():
        common = unit_rms_band_wave(rng, t_s, core) if COMMON_SHARE[band] else None
        kappa = COMMON_SHARE[band]
        own = np.stack([unit_rms_band_wave(rng, t_s, core) for _ in range(N_CHANNELS)])
        mix = np.sqrt(1.0 - kappa) * own
        if common is not None:
            mix = mix + np.sqrt(kappa) * common[None, :]
        if band == "alpha":
            amps = subject.alpha_rms_open_uv * gains_post
            osc = amps[:, None] * mix * (state_mult[None, :] * alpha_mult)
            osc *= slow_amplitude_modulation(rng, t_s, subject.alpha_am_depth)[None, :]
        elif band == "theta":
            amps = subject.theta_rms_f_uv * _THETA_GAINS * theta_mult
            osc = amps[:, None] * mix
            osc *= slow_amplitude_modulation(rng, t_s, 0.30)[None, :]
        elif band == "delta":
            amps = np.full(N_CHANNELS, subject.delta_rms_uv)
            osc = amps[:, None] * mix
        else:  # beta
            amps = subject.beta_rms_c_uv * _BETA_GAINS
            osc = amps[:, None] * mix
        amplitude += osc.T

    # --- 1/f background + electrode offset ---
    for c in range(N_CHANNELS):
        amplitude[:, c] += background_noise_uv(rng, n, fs_hz,
                                               subject.background_rms_uv)
        amplitude[:, c] += rng.uniform(-DC_OFFSET_UV, DC_OFFSET_UV)

    # --- EOG artefacts (equations 3, 10) ---
    rate_open = subject.blink_rate_per_min * faults.blink_rate_mult
    blink_times = _poisson_times(rng, rate_open, duration_s)
    if blink_times.size:
        keep = ((true_state[np.minimum((blink_times * fs_hz).astype(int), n - 1)]
                 == int(State.EYES_OPEN)) | (
            rng.random(blink_times.size) < EYES_CLOSED_BLINK_FACTOR))
        blink_times = blink_times[keep]
    if blink_times.size:
        amps = subject.blink_amplitude_uv * rng.uniform(
            1.0 - BLINK_ASYMMETRY, 1.0 + BLINK_ASYMMETRY, blink_times.size)
        sigmas = subject.blink_sigma_s * rng.uniform(
            1.0 - BLINK_ASYMMETRY, 1.0 + BLINK_ASYMMETRY, blink_times.size)
        blink_wave = _gaussian_train(t_s, blink_times, amps, sigmas)
        amplitude += blink_wave[:, None] * gains_blink[None, :]
    eye_times = _poisson_times(rng, subject.slow_eye_rate_per_min, duration_s)
    if eye_times.size:
        amps = subject.slow_eye_amp_uv * rng.uniform(0.8, 1.2, eye_times.size)
        eye_wave = _gaussian_train(t_s, eye_times, amps,
                                   np.full(eye_times.size, SLOW_EYE_SIGMA_S))
        amplitude += eye_wave[:, None] * gains_blink[None, :]

    # --- faults ---
    if faults.line_freq_hz is not None:
        phase = rng.uniform(0.0, 2.0 * np.pi)
        gains = 1.0 + LINE_GAIN_JITTER * rng.uniform(-1.0, 1.0, N_CHANNELS)
        line = np.sin(2.0 * np.pi * faults.line_freq_hz * t_s + phase)
        amplitude += line[:, None] * (faults.line_amp_uv * gains[None, :])
    if faults.drift_channels:
        span = max(duration_s - faults.drift_start_s, 1e-6)
        ramp = faults.drift_amp_uv * np.clip((t_s - faults.drift_start_s) / span,
                                             0.0, 1.0)
        for c in faults.drift_channels:
            amplitude[:, c] += ramp
    if faults.pop_channels:
        for c in faults.pop_channels:
            for t0 in faults.pop_times_s:
                if t0 < duration_s:
                    amplitude[:, c] += faults.pop_amp_uv * np.exp(
                        -np.maximum(t_s - t0, 0.0) / POP_TAU_S) * (t_s >= t0)
    if faults.saturate_channels:
        # amplifier input stage slammed rail-to-rail (a hard-saturated front end
        # oscillates between the rails; every sample sits at +/- full scale)
        mask = t_s >= faults.saturate_from_s
        square = np.sign(np.sin(2.0 * np.pi * SATURATION_OSC_HZ * t_s))
        for c in faults.saturate_channels:
            amplitude[mask, c] = FULL_SCALE_UV * square[mask]

    # --- sensor noise, dead electrodes, ADC (equations 5, 11) ---
    noise = rng.normal(0.0, subject.noise_sd_uv * faults.noise_scale,
                       (n, N_CHANNELS))
    amplitude += noise
    for c in faults.dead_channels:
        amplitude[:, c] = DEAD_RESIDUAL_FRAC * noise[:, c]
    data = np.clip(np.round(amplitude / ADC_STEP_UV) * ADC_STEP_UV,
                   -FULL_SCALE_UV, FULL_SCALE_UV)

    return Recording(data_uv=data, fs_hz=fs_hz, duration_s=duration_s,
                     channel_labels=CHANNEL_LABELS, true_state=true_state,
                     drowsy=drowsy, seed=seed)
