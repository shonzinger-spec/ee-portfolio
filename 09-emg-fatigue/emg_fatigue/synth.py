"""Surface-EMG signal synthesis: MUAP propagation, interference and the recorded trace.

Spatial MUAP profile. Unit k's action potential is a fixed spatial profile w_k(z) along the
muscle-fiber direction (z in mm, origin at the innervation zone IZ). Surface profiles are the
2nd (biphasic) or 3rd (triphasic) spatial derivative of a Gaussian of width sigma_k,

    w_biphasic(z)  = (1 - z^2/sigma_k^2) * exp(-z^2 / (2 sigma_k^2))            (12)
    w_triphasic(z) = (z/sigma_k) * (3 - z^2/sigma_k^2) * exp(-z^2/(2 sigma_k^2))

normalised to unit L2 norm and smoothed by the subcutaneous tissue, which acts as a spatial
low-pass with a length constant that grows with the unit's depth d_k:

    w_eff,k = w_k (*) lambda_t * exp(-|z|/lambda_t),  lambda_t = 1.8 + 0.14 d_k  (13)

Channel kernels. A high-density linear array of N_CHANNELS electrode pairs sits at signed
distances x_c from the IZ (inter-electrode distance IED_MM). After a spike at time t_s the
two excitation waves travel along the fiber at the unit's current conduction velocity v, so
the potential at channel c is the spatial profile traversed at that speed:

    h_{k,c}(tau; v) = a_k * exp(-d_k/ATT_LEN_MM) * w_eff,k(x_c - sign(x_c) * v * tau)   (14)

with tau the time since the spike. Every temporal feature of h - duration, rise, zero
crossings - scales with 1/v while the profile itself is unchanged, therefore the spectral
moments of h scale exactly linearly with v: h(tau; v) = h(tau * v / v_ref; v_ref) re-sampled.
This identity is the conduction-velocity -> spectrum mechanism the whole project measures:
as fatigue lowers v (physiology equation 6), MNF and MDF of every unit fall proportionally.

Channel signal. The EMG is the superposition of all units' spike trains convolved with their
current kernels, computed per segment of SEGMENT_S with the segment's frozen velocities
(overlap-add across segment boundaries), plus a deep low-level background pool from
neighbouring musculature (crosstalk), sensor noise, mains interference, motion artefact, ECG
crosstalk, and the ADC model (quantisation + full-scale rails):

    u_c(t) = sum_k sum_spikes h_{k,c}(t - t_s; v_k(t_s)) + interference + noise        (15)
    x_c    = clip(round(u_c / ADC_STEP_UV) * ADC_STEP_UV, +/- FULL_SCALE_UV)           (16)

Faults inject on top of the healthy trace: powerline sinusoid at 50 or 60 Hz, tap/lift
motion bursts, an ECG spike train, detached electrodes (slow high-amplitude drift with
rail clipping, no MUAP content), dropped-out electrodes (pure sensor noise) and a global
noise-scale factor.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from scipy import signal as sp_signal

from . import physiology as phys
from .physiology import Subject, ServoTrace

# --- recording front end (equations 14-16) ---
FS_HZ = 1000.0                   # sample rate (SENIAM-style: >= 1 kHz for surface EMG)
N_CHANNELS = 6                   # high-density linear array, 3 pairs per side of the IZ
IED_MM = 10.0                    # inter-electrode distance along the fiber direction
CHANNEL_OFFSETS_MM = (-IED_MM * 2.5, -IED_MM * 1.5, -IED_MM * 0.5,
                      IED_MM * 0.5, IED_MM * 1.5, IED_MM * 2.5)   # matches SimConfig
# (the default 6-channel array: IED 10 mm spacing centred on the innervation zone)
DURATION_S = 36.0                # sustained-contraction length used by the study
SEGMENT_S = 2.0                  # velocity frozen per segment (overlap-add reassembly)
SPATIAL_DZ_MM = 0.25             # spatial grid step for the MUAP profiles
ADC_STEP_UV = 0.15               # input-referred ADC LSB (24-bit delta-sigma front end)
INPUT_NOISE_SD_UV = 2.0          # input-referred broadband electrode/amplifier noise
FULL_SCALE_UV = 5000.0           # amplifier rails at +/- 5 mV
TISSUE_LAMBDA0_MM = 1.8          # spatial low-pass length at zero depth (equation 13)
TISSUE_LAMBDA_PER_MM = 0.14      # deeper units are smoothed more

# --- interference / fault models ---
ECG_SIGMA_S = 0.012              # QRS width (gaussian-derivative shape)
ECG_TW_SIGMA_S = 0.06            # T-wave width
ECG_TW_FRAC = 0.25               # T-wave amplitude fraction of the QRS
ECG_TW_DELAY_S = 0.32
MOTION_RING_HZ = (30.0, 220.0)   # tap burst band (in-band with the EMG on purpose)
MOTION_DUR_S = 0.30              # raised-cosine burst length per tap


@dataclass(frozen=True)
class SimConfig:
    """Recording geometry and front-end settings; validated on construction."""

    fs_hz: float = FS_HZ
    duration_s: float = DURATION_S
    n_channels: int = N_CHANNELS
    ied_mm: float = IED_MM
    noise_sd_uv: float = INPUT_NOISE_SD_UV
    adc_step_uv: float = ADC_STEP_UV
    full_scale_uv: float = FULL_SCALE_UV
    segment_s: float = SEGMENT_S

    @property
    def channel_offsets_mm(self) -> np.ndarray:
        """Signed distances of the channels from the innervation zone (symmetric array).

        Channels sit ied_mm apart, centred on the IZ: for an even count the IZ falls
        between the two middle channels (SENIAM practice: do not place an electrode on
        the IZ); an odd count necessarily puts the middle channel on it.
        """
        return self.ied_mm * (np.arange(self.n_channels) - (self.n_channels - 1) / 2.0)

    @property
    def n_samples(self) -> int:
        return int(round(self.duration_s * self.fs_hz))

    def __post_init__(self):
        if not 200.0 <= self.fs_hz <= 5000.0:
            raise ValueError("sample rate outside 200-5000 Hz")
        if not 2.0 <= self.duration_s <= 600.0:
            raise ValueError("duration outside 2-600 s")
        if self.n_channels < 2 or self.n_channels > 32:
            raise ValueError("channel count outside 2-32")
        if self.ied_mm <= 0.0:
            raise ValueError("inter-electrode distance must be positive")
        if self.noise_sd_uv <= 0.0 or self.adc_step_uv <= 0.0:
            raise ValueError("noise and ADC step must be positive")
        if self.full_scale_uv <= 0.0:
            raise ValueError("full scale must be positive")
        if not 0.1 <= self.segment_s <= 10.0:
            raise ValueError("segment length outside 0.1-10 s")


@dataclass(frozen=True)
class Faults:
    """Fault conditions injected into a recording (all default to healthy)."""

    line_freq_hz: float | None = None      # mains interference frequency (50 or 60)
    line_amp_uv: float = 0.0
    motion_taps_s: tuple[float, ...] = ()  # tap/electrode-lift times
    motion_amp_uv: float = 0.0
    ecg_amp_uv: float = 0.0                # ECG crosstalk amplitude (0 = none)
    ecg_bpm: float = 60.0
    detach_channels: tuple[int, ...] = ()  # electrodes losing contact (drift + rails)
    dropout_channels: tuple[int, ...] = () # electrodes fully disconnected (noise only)
    noise_scale: float = 1.0               # global multiplier on the sensor noise
    exhaustion_s: float | None = None      # task failure time (force collapses)

    def __post_init__(self):
        if self.line_freq_hz is not None:
            if self.line_freq_hz not in (50.0, 60.0):
                raise ValueError("mains frequency must be 50 or 60 Hz")
            if self.line_amp_uv <= 0.0:
                raise ValueError("line interference needs a positive amplitude")
        if self.line_freq_hz is None and self.line_amp_uv != 0.0:
            raise ValueError("line amplitude given without a mains frequency")
        if self.motion_amp_uv < 0.0 or (self.motion_amp_uv == 0.0 and self.motion_taps_s):
            raise ValueError("motion taps need a positive amplitude")
        if self.ecg_amp_uv < 0.0:
            raise ValueError("ECG amplitude must be >= 0")
        if not 30.0 <= self.ecg_bpm <= 200.0:
            raise ValueError("ECG rate outside 30-200 bpm")
        if self.noise_scale <= 0.0:
            raise ValueError("noise scale must be positive")
        if self.exhaustion_s is not None and self.exhaustion_s <= 0.0:
            raise ValueError("exhaustion time must be positive")
        if set(self.detach_channels) & set(self.dropout_channels):
            raise ValueError("a channel cannot be both detached and dropped out")


@dataclass
class Recording:
    """What the fatigue monitor receives: channel voltages plus the force channel."""

    data_uv: np.ndarray            # (n_channels, n_samples)
    force_frac: np.ndarray         # (n_samples,) measured force in MVC fractions
    target_frac: float             # protocol target in MVC fractions
    fs_hz: float
    duration_s: float
    channel_offsets_mm: np.ndarray

    @property
    def n_channels(self) -> int:
        return int(self.data_uv.shape[0])

    @property
    def n_samples(self) -> int:
        return int(self.data_uv.shape[1])


@dataclass
class PlantedTruth:
    """Ground truth computed from the model internals (never shown to the analyzer)."""

    fatigue_index_per_s: float     # equation (11): planted normalized MNF slope
    lambda_subj_per_s: float
    mnf0_pool_hz: float            # power-weighted pool MNF at t = 0
    cv0_pool_m_s: float            # power-weighted mean conduction velocity at t = 0
    cv_end_pool_m_s: float         # same at the end of the contraction
    mean_rate_hz: np.ndarray       # time-mean firing rate per unit (truth weights)


@dataclass
class SimulationResult:
    """One simulated contraction: recording, planted truth and servo diagnostics."""

    subject: Subject
    config: SimConfig
    faults: Faults
    recording: Recording
    planted: PlantedTruth
    servo: ServoTrace
    mnf0_per_mu_hz: np.ndarray     # per-unit in-band MNF at v0 (diagnostic)


# ---------------------------------------------------------------- spatial profiles

def tissue_lambda_mm(depth_mm: np.ndarray | float) -> np.ndarray | float:
    """Spatial smoothing length constant lambda_t(d), equation (13)."""
    return TISSUE_LAMBDA0_MM + TISSUE_LAMBDA_PER_MM * np.asarray(depth_mm, dtype=float)


def spatial_grid_mm(config: SimConfig, subject: Subject) -> np.ndarray:
    """z grid covering every (channel, kernel) argument with margin, equation (14)."""
    lambda_max = float(np.max(tissue_lambda_mm(subject.depth_mm)))
    half = (float(np.max(np.abs(config.channel_offsets_mm)))
            + 3.0 * float(np.max(subject.muap_sigma_mm)) + 3.0 * lambda_max + 5.0)
    return np.arange(-half, half + SPATIAL_DZ_MM / 2, SPATIAL_DZ_MM)


def muap_spatial_profiles(subject: Subject, z_mm: np.ndarray) -> np.ndarray:
    """Unit-peak spatial MUAP profiles w_eff,k(z), equations (12)-(13), one row per unit.

    Normalised to unit maximum absolute value so the kernel peak at the surface equals
    the unit's amplitude a_k scaled by its depth attenuation - the amplitude a subject
    would measure for one isolated firing.
    """
    sigma = subject.muap_sigma_mm[:, None]
    z = z_mm[None, :]
    u = z / sigma
    biphasic = (1.0 - u ** 2) * np.exp(-0.5 * u ** 2)
    triphasic = u * (3.0 - u ** 2) * np.exp(-0.5 * u ** 2)
    profiles = np.where(subject.triphasic[:, None], triphasic, biphasic)
    # tissue smoothing: normalised exponential kernel, truncated at +/- 6 lambda
    lam = np.asarray(tissue_lambda_mm(subject.depth_mm))[:, None]
    half_width = int(np.ceil(6.0 * float(np.max(lam)) / SPATIAL_DZ_MM))
    kz = np.arange(-half_width, half_width + 1) * SPATIAL_DZ_MM
    smooth = np.exp(-np.abs(kz)[None, :] / lam)
    smooth /= smooth.sum(axis=1, keepdims=True)
    smoothed = np.empty_like(profiles)
    for k in range(subject.n_mu):
        smoothed[k] = sp_signal.convolve(profiles[k], smooth[k], mode="same")
    peaks = np.max(np.abs(smoothed), axis=1, keepdims=True)
    return smoothed / np.maximum(peaks, 1e-12)


def kernel_length_samples(config: SimConfig, subject: Subject) -> int:
    """Kernel span: IZ-to-farthest-channel delay + profile pass-through + tissue tail.

    path_mm / (v_m_s * 1000) is the traversal time in seconds (v in m/s = 1000 mm/s);
    samples = time * fs.
    """
    lambda_max = float(np.max(tissue_lambda_mm(subject.depth_mm)))
    path_mm = (float(np.max(np.abs(config.channel_offsets_mm)))
               + 3.0 * float(np.max(subject.muap_sigma_mm)) + 3.0 * lambda_max)
    v_min = float(np.min(subject.cv0_m_s)) * (1.0 - phys.FATIGUE_CAP * phys.ETA_CV)
    time_s = path_mm / max(v_min * 1000.0, 1.0)
    return int(np.clip(np.ceil(time_s * config.fs_hz) + 4, 8, 400))


def channel_kernels(subject: Subject, profiles: np.ndarray, z_mm: np.ndarray,
                    v_m_s: np.ndarray, config: SimConfig,
                    kernel_len: int) -> np.ndarray:
    """Per-(unit, channel) temporal kernels h_{k,c}(tau; v), equation (14).

    v_m_s may hold one velocity per unit (frozen per segment). Returns (n_mu, n_ch, kernel_len).
    """
    x_c = config.channel_offsets_mm                              # (n_ch,), mm
    side = np.sign(x_c)
    side[side == 0.0] = 1.0
    tau_ms = np.arange(kernel_len) * (1000.0 / config.fs_hz)     # (L,), ms
    # 1 m/s == 1 mm/ms, so v in m/s multiplies tau in ms to give mm
    arg = x_c[None, :, None] - (side[None, :, None] * tau_ms[None, None, :]) \
        * np.asarray(v_m_s)[:, None, None]
    idx = np.round((arg - z_mm[0]) / SPATIAL_DZ_MM).astype(int)
    idx = np.clip(idx, 0, z_mm.size - 1)
    kernels = profiles[np.arange(subject.n_mu)[:, None, None], idx]
    amplitude = (subject.amp_uv * np.exp(-subject.depth_mm / phys.ATT_LEN_MM))[:, None, None]
    return kernels * amplitude


def band_kernel_stats(kernel: np.ndarray, fs_hz: float,
                      band_hz: tuple[float, float]) -> tuple[float, float]:
    """In-band (MNF, power) of one kernel window (Hann), equations (17) applied to h.

    The band power is the kernel's contribution to the recording's in-band power per
    spike; it weights the planted-truth average of equation (11) exactly the way the
    recording mixes the units.
    """
    kernel = np.asarray(kernel, dtype=float)
    if kernel.size < 8 or not np.isfinite(kernel).any():
        raise ValueError("kernel needs at least 8 finite samples")
    windowed = kernel * sp_signal.windows.hann(kernel.size, sym=False)
    n_fft = max(2048, kernel.size)
    spectrum = np.abs(np.fft.rfft(windowed, n=n_fft)) ** 2
    freqs = np.fft.rfftfreq(n_fft, 1.0 / fs_hz)
    band = (freqs >= band_hz[0]) & (freqs <= band_hz[1])
    if not band.any() or spectrum[band].sum() <= 0.0:
        raise ValueError("kernel has no power inside the analysis band")
    total = float(np.sum(spectrum[band]))
    mnf = float(np.sum(freqs[band] * spectrum[band]) / total)
    return mnf, total


# ---------------------------------------------------------------- spike trains

def _segment_rates_hz(subject: Subject, servo: ServoTrace, seg_t0: float, seg_t1: float):
    """Piecewise-constant per-unit rates for one segment, evaluated at its midpoint."""
    t_mid = 0.5 * (seg_t0 + seg_t1)
    fatigue = phys.fatigue_at(t_mid, subject)
    drive = float(np.interp(t_mid, servo.time_s, servo.drive))
    return phys.firing_rates_hz(drive, subject, fatigue)


def spike_trains(subject: Subject, servo: ServoTrace, config: SimConfig,
                 rng: np.random.Generator) -> list[np.ndarray]:
    """Spike-time arrays per unit: all spike times of the contraction (equation 15 source).

    Firing is a Gaussian-jittered renewal process at the piecewise-constant segment rate
    (JITTER_ISI_FRAC relative jitter, hard refractory floor). Times are carried across
    segment boundaries so rates step but trains stay continuous.
    """
    seg_edges = np.arange(0.0, config.duration_s + config.segment_s / 2, config.segment_s)
    seg_edges[-1] = config.duration_s
    n_seg = len(seg_edges) - 1
    t_next = np.full(subject.n_mu, np.nan)
    times_per_mu: list[list[float]] = [[] for _ in range(subject.n_mu)]
    for seg in range(n_seg):
        t0, t1 = float(seg_edges[seg]), float(seg_edges[seg + 1])
        rates = _segment_rates_hz(subject, servo, t0, t1)
        for k in range(subject.n_mu):
            if rates[k] <= 0.0:
                continue
            if not np.isfinite(t_next[k]):
                t_next[k] = t0 + rng.uniform(0.0, 1.0 / rates[k])
            while t_next[k] < t1:
                if t_next[k] >= t0:
                    times_per_mu[k].append(t_next[k])
                isi = 1.0 / rates[k] * (1.0 + rng.normal(0.0, phys.JITTER_ISI_FRAC))
                t_next[k] += max(isi, phys.REFRACTORY_S)
    return [np.sort(np.asarray(t)) for t in times_per_mu]


# ---------------------------------------------------------------- interference models

def line_waveform_uv(t_s: np.ndarray, faults: Faults,
                     rng: np.random.Generator) -> np.ndarray:
    """Mains interference: fundamental at 50/60 Hz plus a 0.3x second harmonic."""
    if faults.line_freq_hz is None:
        return np.zeros(t_s.shape)
    phase = rng.uniform(0.0, 2.0 * np.pi)
    fundamental = np.sin(2.0 * np.pi * faults.line_freq_hz * t_s + phase)
    harmonic = 0.3 * np.sin(2.0 * np.pi * 2.0 * faults.line_freq_hz * t_s + 1.7 * phase)
    return faults.line_amp_uv * (fundamental + harmonic)


def motion_waveform_uv(t_s: np.ndarray, faults: Faults,
                       rng: np.random.Generator) -> np.ndarray:
    """Tap / electrode-lift artefact: raised-cosine bursts of band-limited noise.

    The burst band MOTION_RING_HZ overlaps the EMG band on purpose - a real tap shakes the
    electrode and cable and produces exactly the in-band thump the artefact mask must catch.
    """
    if not faults.motion_taps_s or faults.motion_amp_uv <= 0.0:
        return np.zeros(t_s.shape)
    dt = float(t_s[1] - t_s[0]) if t_s.size > 1 else 1.0
    white = rng.normal(0.0, 1.0, t_s.size)
    sos = sp_signal.butter(3, MOTION_RING_HZ, btype="bandpass", fs=1.0 / dt, output="sos")
    burst = sp_signal.sosfiltfilt(sos, white)
    burst /= max(float(np.std(burst)), 1e-12)
    wave = np.zeros(t_s.shape)
    for t_tap in faults.motion_taps_s:
        env = np.clip(1.0 - np.abs(t_s - t_tap) / MOTION_DUR_S, 0.0, 1.0)
        wave += (0.5 - 0.5 * np.cos(np.pi * env)) * burst
    return faults.motion_amp_uv * wave / max(np.sqrt(np.mean(wave ** 2)), 1e-12)


def ecg_waveform_uv(t_s: np.ndarray, faults: Faults,
                    rng: np.random.Generator) -> np.ndarray:
    """ECG crosstalk: QRS (gaussian derivative) plus a smaller, wider T-wave, ~1 Hz train."""
    if faults.ecg_amp_uv <= 0.0:
        return np.zeros(t_s.shape)
    dt = float(t_s[1] - t_s[0]) if t_s.size > 1 else 1.0
    rr_s = 60.0 / faults.ecg_bpm
    wave = np.zeros(t_s.shape)
    t_beat = rng.uniform(0.0, rr_s)
    while t_beat < t_s[-1] + 0.5:
        qrs = (-(t_s - t_beat) / ECG_SIGMA_S
               * np.exp(-0.5 * ((t_s - t_beat) / ECG_SIGMA_S) ** 2))
        t_wave = t_beat + ECG_TW_DELAY_S
        tw = (ECG_TW_FRAC * np.exp(-0.5 * ((t_s - t_wave) / ECG_TW_SIGMA_S) ** 2))
        wave += qrs + tw
        t_beat += rr_s * (1.0 + rng.normal(0.0, 0.03))
    peak = float(np.max(np.abs(wave))) or 1.0
    return faults.ecg_amp_uv * wave / peak


def detached_channel_uv(t_s: np.ndarray, config: SimConfig,
                        rng: np.random.Generator) -> np.ndarray:
    """Detached electrode: no MUAP content, slow large drift, clipped at the rails."""
    dt = 1.0 / config.fs_hz
    n = t_s.size
    drift = np.zeros(n)
    step_sigma = 900.0 * np.sqrt(dt)               # ~0.9 mV/s of random-walk drift
    noise = rng.normal(0.0, step_sigma, n)
    for i in range(1, n):
        drift[i] = drift[i - 1] + noise[i] - drift[i - 1] * 0.02 * dt
    drift *= 3500.0 / max(float(np.max(np.abs(drift))) or 1.0, 1.0)
    micro = rng.normal(0.0, 30.0, n)
    return np.clip(drift + micro, -config.full_scale_uv, config.full_scale_uv)


def dropout_channel_uv(t_s: np.ndarray, config: SimConfig,
                       rng: np.random.Generator) -> np.ndarray:
    """Disconnected electrode: the amplifier sees only its own input noise."""
    return rng.normal(0.0, config.noise_sd_uv, t_s.size)


# ---------------------------------------------------------------- full recording

def run_contraction(subject: Subject, seed: int, config: SimConfig | None = None,
                    faults: Faults | None = None) -> SimulationResult:
    """Simulate one sustained isometric contraction and return recording + planted truth.

    The analyzer only ever sees `result.recording`; everything in `planted` and `servo`
    is model-side ground truth and diagnostics.
    """
    config = config or SimConfig()
    faults = faults or Faults()
    phys.validate_subject(subject)
    rng = np.random.default_rng(seed)
    servo = phys.run_servo(subject, config.duration_s, rng,
                           exhaustion_s=faults.exhaustion_s)

    z_mm = spatial_grid_mm(config, subject)
    profiles = muap_spatial_profiles(subject, z_mm)
    kernel_len = kernel_length_samples(config, subject)
    n_seg = int(np.ceil(config.duration_s / config.segment_s))
    seg_n = int(round(config.segment_s * config.fs_hz))
    n_samples = config.n_samples
    padded = np.zeros((config.n_channels, n_samples + kernel_len + seg_n))

    # per-unit in-band MNF and power at the baseline velocity (feeds the planted truth)
    kernels0 = channel_kernels(subject, profiles, z_mm, subject.cv0_m_s, config, kernel_len)
    stats0 = [band_kernel_stats(kernels0[k, min(1, config.n_channels - 1)],
                                config.fs_hz, (20.0, 400.0))
              for k in range(subject.n_mu)]
    mnf0 = np.array([s[0] for s in stats0])
    power0 = np.array([s[1] for s in stats0])

    trains = spike_trains(subject, servo, config, rng)
    seg_edges = np.arange(0.0, config.duration_s + config.segment_s / 2, config.segment_s)
    seg_edges[-1] = config.duration_s
    for seg in range(n_seg):
        t0, t1 = float(seg_edges[seg]), float(seg_edges[seg + 1])
        fatigue = phys.fatigue_at(t0 + 0.5 * config.segment_s, subject)
        v_seg = phys.conduction_velocity_m_s(subject, fatigue)
        kernels = channel_kernels(subject, profiles, z_mm, v_seg, config, kernel_len)
        block = np.zeros((subject.n_mu, 1, seg_n))
        for k in range(subject.n_mu):
            times = trains[k]
            if times.size == 0:
                continue
            inside = times[(times >= t0) & (times < t1)]
            if inside.size == 0:
                continue
            idx = np.clip(np.round((inside - t0) * config.fs_hz).astype(int), 0, seg_n - 1)
            block[k, 0, idx] += 1.0
        conv_len = seg_n + kernel_len - 1
        lo = int(round(t0 * config.fs_hz))
        for c in range(config.n_channels):
            conv = sp_signal.fftconvolve(block, kernels[:, c][:, None, :], axes=2)
            padded[c, lo:lo + conv_len] += conv[:, 0, :].sum(axis=0)
    emg = padded[:, :n_samples]

    # interference and noise on every channel
    t_s = np.arange(n_samples) / config.fs_hz
    shared = emg + (line_waveform_uv(t_s, faults, rng) + motion_waveform_uv(t_s, faults, rng)
                    + ecg_waveform_uv(t_s, faults, rng))[None, :]
    shared += rng.normal(0.0, config.noise_sd_uv * faults.noise_scale, shared.shape)

    # detach / dropout replace whole channels (their MUAP content is lost with the contact)
    for ch in faults.detach_channels:
        shared[ch] = detached_channel_uv(t_s, config, rng)
    for ch in faults.dropout_channels:
        shared[ch] = dropout_channel_uv(t_s, config, rng)

    # ADC: quantisation then full-scale rails (equation 16)
    data = np.clip(np.round(shared / config.adc_step_uv) * config.adc_step_uv,
                   -config.full_scale_uv, config.full_scale_uv)

    # ---- planted truth, equations (10)-(11) ----
    rates_mean = servo.mean_rate_per_mu(subject)
    weights = power0 * rates_mean          # in-band power x firing rate = contribution
    weight_sum = float(np.sum(weights))
    if weight_sum <= 0.0:
        raise ValueError("no unit contributed to the recording; check the task level")
    lambda_k = subject.lambda_per_mu
    planted_index = float(np.sum(weights * mnf0 * lambda_k) / np.sum(weights * mnf0))
    fatigue_end = phys.fatigue_at(config.duration_s, subject)
    cv0_pool = float(np.sum(weights * subject.cv0_m_s) / weight_sum)
    cv_end_pool = float(np.sum(weights * phys.conduction_velocity_m_s(subject, fatigue_end))
                        / weight_sum)

    recording = Recording(
        data_uv=data,
        force_frac=np.interp(np.arange(n_samples) / config.fs_hz, servo.time_s,
                             servo.force_frac),
        target_frac=subject.pct_mvc / 100.0,
        fs_hz=config.fs_hz,
        duration_s=config.duration_s,
        channel_offsets_mm=config.channel_offsets_mm,
    )
    planted = PlantedTruth(
        fatigue_index_per_s=planted_index,
        lambda_subj_per_s=subject.lambda_subj_per_s,
        mnf0_pool_hz=float(np.sum(weights * mnf0) / weight_sum),
        cv0_pool_m_s=cv0_pool,
        cv_end_pool_m_s=cv_end_pool,
        mean_rate_hz=rates_mean,
    )
    return SimulationResult(subject=subject, config=config, faults=faults,
                            recording=recording, planted=planted, servo=servo,
                            mnf0_per_mu_hz=mnf0)
