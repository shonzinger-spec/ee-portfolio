"""The hearing-aid processing pipeline: input guard -> DC/rumble high-pass ->
crossover bank -> per-band look-ahead AGC -> band sum -> output limiter.

Signal path (mono, block-based; every operation is causal - the only "future"
the gain ever sees enters through the fixed look-ahead delay lines, which a
real aid implements as memory):

  1. sanitize_input: NaN/Inf -> 0 (flagged), samples beyond the ADC rails
     clamped to the rails (flagged). A wrong sample is never passed through
     silently.
  2. input high-pass (2nd-order Butterworth at input_hpf_hz): rejects DC and
     rumble below the aid's band, so a DC offset cannot drive the AGC.
  3. crossover bank (crossovers.py): 7 bands, exactly flat power sum.
  4. per band: envelope = AttackReleaseDetector(|x_b|) on the UNdelayed signal;
     gain = GainComputer table lookup; output_b[n] = x_b[n - L] * gain[n] with
     L = look-ahead - the AUDIO waits, the GAIN is already up to date.
  5. sum the bands (power sum of the bank is 1, so the sum is energy-honest).
  6. OutputLimiter on the sum: broadband peak guard with its own look-ahead,
     instant attack, exponential release.
  7. hard output guard: final clip at +/- HARD_GUARD with a count - if this
     ever fires the look-ahead limiter failed, and the flag says so instead of
     hiding it.

Every outcome carries a Status bit field; a number is never shown without the
conditions that apply.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from enum import IntFlag

import numpy as np
from scipy import signal as sp_signal

from . import crossovers
from .compression import (
    GainComputer, OutputLimiter, nal_r_target_gain_db, validate_law_params,
)
from .envelopes import (
    AttackReleaseDetector, lookahead_samples, one_pole_coeff,
)

# ----------------------------------------------------------------------------------------
# Constants
# ----------------------------------------------------------------------------------------
RAIL = 1.0                        # input ADC rails (+/- full scale)
HARD_GUARD = 0.999                # final output clip level (never relied on)
SILENCE_RMS_DBFS = -100.0         # block rms below this = SILENCE
SILENCE_RMS = 10.0 ** (SILENCE_RMS_DBFS / 20.0)

DEFAULT_AUDIOGRAM_DB_HL = (20.0, 20.0, 25.0, 30.0, 35.0, 45.0, 55.0)
# mild sloping sensorineural loss, one value per band - synthetic, design shape


class Status(IntFlag):
    OK = 0
    SILENCE = 1            # block rms under the silence floor: gain stays prescribed
    CLIPPED_INPUT = 2      # samples clamped at the ADC rails (counted)
    NONFINITE_INPUT = 4    # NaN/Inf replaced by 0 before processing (counted)
    DENORMAL_FLUSH = 8     # envelope states flushed from the denormal range
    COMP_CEILING = 16      # some band's gain reduction touched the ceiling
    LIMITER_ENGAGED = 32   # output limiter reduced more than 0.1 dB
    OUTPUT_GUARD = 64      # final hard clip used: the limiter did NOT contain it


def sanitize_input(x, rail: float = RAIL):
    """Input guard. Returns (clean, n_nonfinite, n_clipped).

    NaN/Inf become exact zeros (flagged by the caller) and samples beyond the
    rails are clamped - both are counts the caller turns into status bits, so
    a broken front end is reported, never passed through in silence.
    """
    x = np.asarray(x, dtype=float)
    if not rail > 0.0:
        raise ValueError(f"ADC rail must be > 0, got {rail:g}")
    nonfinite = ~np.isfinite(x)
    clean = np.where(nonfinite, 0.0, x)
    clipped = np.abs(clean) > rail
    clean = np.clip(clean, -rail, rail)
    return clean, int(nonfinite.sum()), int(clipped.sum())


@dataclass(frozen=True)
class CompressorConfig:
    """Every design number of the aid. Frozen: mutants rebuild it, never edit.

    __post_init__ validates every field at construction, so an impossible
    configuration (non-increasing edges, a zero time constant, a ratio below
    1:1, a ceiling above full scale) raises ValueError immediately instead of
    producing a silently wrong design.
    """
    fs_hz: float = 16000.0
    band_edges_hz: tuple = crossovers.BAND_EDGE_FREQS_HZ
    input_hpf_hz: float = 80.0        # DC / rumble rejection before the bank
    # per-band AGC
    lookahead_ms: float = 3.0         # audio delay; the gain anticipates by this
    attack_ms: float = 5.0            # envelope attack time constant
    release_ms: float = 100.0         # envelope release time constant
    threshold_dbfs: float = -46.0     # envelope threshold (54 dB SPL equivalent)
    knee_width_db: float = 8.0        # soft-knee width around the threshold
    comp_ratio: float = 2.0           # compression ratio above the knee
    max_gain_reduction_db: float = 18.0   # per-band reduction ceiling
    # output limiter
    limiter_ceiling_dbfs: float = -1.0
    limiter_release_ms: float = 60.0
    limiter_lookahead_ms: float = 2.0
    # prescriptive targets
    audiogram_db_hl: tuple = DEFAULT_AUDIOGRAM_DB_HL

    def __post_init__(self):
        edges = tuple(float(e) for e in self.band_edges_hz)
        crossovers.validate_edges(edges, self.fs_hz)
        if not 0.0 < self.input_hpf_hz < 0.45 * 0.5 * float(self.fs_hz):
            raise ValueError(
                f"input HPF corner {self.input_hpf_hz:g} Hz out of range at fs "
                f"{self.fs_hz:g}")
        lookahead_samples(self.lookahead_ms, self.fs_hz)      # raises if < 0
        one_pole_coeff(self.attack_ms * 1e-3, self.fs_hz)    # raises if <= 0
        one_pole_coeff(self.release_ms * 1e-3, self.fs_hz)   # raises if <= 0
        validate_law_params(self.threshold_dbfs, self.knee_width_db,
                            self.comp_ratio, self.max_gain_reduction_db)
        OutputLimiter(self.limiter_ceiling_dbfs, self.limiter_release_ms,
                      self.limiter_lookahead_ms, self.fs_hz)
        if len(self.audiogram_db_hl) != len(edges) + 1:
            raise ValueError(
                f"audiogram needs one value per band ({len(edges) + 1}), got "
                f"{len(self.audiogram_db_hl)}")
        if any(not 0.0 <= float(h) <= 120.0 for h in self.audiogram_db_hl):
            raise ValueError(
                f"audiogram values must lie in [0, 120] dB HL, got "
                f"{tuple(self.audiogram_db_hl)}")


@dataclass
class ProcessResult:
    """One processed block plus everything worth reporting about it."""
    output: np.ndarray
    status: Status
    n_nonfinite: int = 0
    n_clipped: int = 0
    n_output_guard: int = 0
    n_denormal_flush: int = 0
    limiter_max_reduction_db: float = 0.0
    limiter_engaged: bool = False
    limiter_reduction_db: np.ndarray = field(default_factory=lambda: np.empty(0))
    input_rms_dbfs: float = 0.0
    band_gain_db: np.ndarray = field(default_factory=lambda: np.empty((0, 0)))
    band_reduction_db: np.ndarray = field(default_factory=lambda: np.empty((0, 0)))
    band_env: np.ndarray = field(default_factory=lambda: np.empty((0, 0)))
    band_output: np.ndarray | None = None      # only when record_bands=True

    @property
    def status_name(self) -> str:
        """'|'-joined flag names, OK when no bit is set (06-ppg convention)."""
        if self.status == Status.OK:
            return "OK"
        return "|".join(bit.name for bit in Status if bit in self.status
                        and bit.name != "OK")


class HearingAidPipeline:
    """Multi-band dynamic range compressor for the synthetic hearing aid."""

    def __init__(self, config: CompressorConfig):
        cfg = config
        self.config = cfg
        self.fs_hz = float(cfg.fs_hz)
        self.edges_hz = tuple(float(e) for e in cfg.band_edges_hz)
        crossovers.validate_edges(self.edges_hz, self.fs_hz)
        self.sections = crossovers.design_band_sections(self.edges_hz, self.fs_hz)
        self.n_bands = len(self.sections)
        self.centers_hz = crossovers.band_center_freqs_hz(self.edges_hz, self.fs_hz)
        if len(cfg.audiogram_db_hl) != self.n_bands:
            raise ValueError(
                f"audiogram needs one value per band ({self.n_bands}), got "
                f"{len(cfg.audiogram_db_hl)}")
        if not 0.0 < cfg.input_hpf_hz < 0.45 * 0.5 * self.fs_hz:
            raise ValueError(
                f"input HPF corner {cfg.input_hpf_hz:g} Hz out of range at fs "
                f"{self.fs_hz:g}")
        self.input_hp_sos = sp_signal.butter(
            2, cfg.input_hpf_hz, btype="highpass", fs=self.fs_hz, output="sos")
        self.detectors = [AttackReleaseDetector(cfg.attack_ms, cfg.release_ms,
                                                self.fs_hz)
                          for _ in range(self.n_bands)]
        self.delay_samples = lookahead_samples(cfg.lookahead_ms, self.fs_hz)
        self.prescriptive_gain_db = nal_r_target_gain_db(
            cfg.audiogram_db_hl, self.centers_hz)
        self.computer = GainComputer(self.prescriptive_gain_db,
                                     cfg.threshold_dbfs, cfg.knee_width_db,
                                     cfg.comp_ratio, cfg.max_gain_reduction_db)
        self.limiter = OutputLimiter(cfg.limiter_ceiling_dbfs,
                                     cfg.limiter_release_ms,
                                     cfg.limiter_lookahead_ms, self.fs_hz)
        self.min_block_samples = (self.delay_samples
                                  + self.limiter.delay_samples + 16)
        # per-band group delay at the band centre (latency budget, section S)
        self.band_group_delay_ms = tuple(
            1e3 * crossovers.band_group_delay_s(sos, f, self.fs_hz)
            for sos, f in zip(self.sections, self.centers_hz))
        self.max_band_group_delay_ms = max(self.band_group_delay_ms)

    # ------------------------------------------------------------------ core
    def process(self, x, fs_hz: float | None = None,
                record_bands: bool = False) -> ProcessResult:
        """Process one mono block. fs_hz must match the configured rate when
        given - a mismatch raises instead of resampling silently."""
        x = np.asarray(x, dtype=float)
        if x.ndim != 1 or x.size == 0:
            raise ValueError("input must be a non-empty 1-D block")
        if fs_hz is not None and float(fs_hz) != self.fs_hz:
            raise ValueError(
                f"sampling-rate mismatch: block at {float(fs_hz):g} Hz, "
                f"pipeline designed for {self.fs_hz:g} Hz - refusing to "
                f"process at the wrong rate")
        if x.size < self.min_block_samples:
            raise ValueError(
                f"block of {x.size} samples shorter than the look-ahead chain "
                f"({self.min_block_samples} samples)")

        status = Status.OK
        clean, n_nonfinite, n_clipped = sanitize_input(x, RAIL)
        if n_nonfinite:
            status |= Status.NONFINITE_INPUT
        if n_clipped:
            status |= Status.CLIPPED_INPUT
        rms = float(np.sqrt(np.mean(clean * clean)))
        rms_dbfs = 20.0 * np.log10(max(rms, 1e-300))
        silent = rms < SILENCE_RMS
        if silent:
            status |= Status.SILENCE

        # 2) DC / rumble high-pass, then 3) crossover bank
        x_hp = sp_signal.sosfilt(self.input_hp_sos, clean)
        band_signals = [sp_signal.sosfilt(sos, x_hp) for sos in self.sections]

        # 4) per-band look-ahead AGC
        n = x.size
        delay = self.delay_samples
        band_gain_db = np.empty((self.n_bands, n))
        band_reduction_db = np.empty((self.n_bands, n))
        band_env = np.empty((self.n_bands, n))
        band_out = np.empty((self.n_bands, n)) if record_bands else None
        n_flush = 0
        total = np.zeros(n)
        for b in range(self.n_bands):
            xb = band_signals[b]
            flush_b, env = self.detectors[b].process(xb)
            n_flush += flush_b
            env_db = 20.0 * np.log10(np.maximum(env, 1e-300))
            gain = self.computer.gain_amplitude(b, env_db)
            gain_db = 20.0 * np.log10(np.maximum(gain, 1e-300))
            band_gain_db[b] = gain_db
            band_reduction_db[b] = self.prescriptive_gain_db[b] - gain_db
            band_env[b] = env
            out_b = np.concatenate([np.zeros(delay), xb[:n - delay]]) * gain
            if record_bands:
                band_out[b] = out_b
            total += out_b
        if np.any(band_reduction_db >= self.config.max_gain_reduction_db - 0.01):
            status |= Status.COMP_CEILING
        if n_flush:
            status |= Status.DENORMAL_FLUSH

        # 6) output limiter, 7) hard guard
        limited, lim_info = self.limiter.process(total)
        over = np.abs(limited) > HARD_GUARD
        n_guard = int(over.sum())
        if n_guard:
            limited = np.clip(limited, -HARD_GUARD, HARD_GUARD)
            status |= Status.OUTPUT_GUARD
        if lim_info["engaged"]:
            status |= Status.LIMITER_ENGAGED

        return ProcessResult(
            output=limited,
            status=status,
            n_nonfinite=n_nonfinite,
            n_clipped=n_clipped,
            n_output_guard=n_guard,
            n_denormal_flush=n_flush,
            limiter_max_reduction_db=lim_info["max_reduction_db"],
            limiter_engaged=lim_info["engaged"],
            limiter_reduction_db=lim_info["reduction_db"],
            input_rms_dbfs=rms_dbfs,
            band_gain_db=band_gain_db,
            band_reduction_db=band_reduction_db,
            band_env=band_env,
            band_output=band_out,
        )

    # ------------------------------------------------------------- helpers
    def latency_budget_ms(self) -> float:
        """Worst-case Through latency: deepest band group delay + AGC look-ahead
        + limiter look-ahead (+1 sample of scheduling slack is added by callers
        that need it)."""
        return (self.max_band_group_delay_ms + self.config.lookahead_ms
                + self.config.limiter_lookahead_ms)


def pipeline_for_fs(fs_hz: float, base: CompressorConfig | None = None
                    ) -> HearingAidPipeline:
    """The same design re-derived at another sampling rate (rate-independence
    check in main.py): every coefficient is a function of fs_hz."""
    cfg = base or CompressorConfig()
    return HearingAidPipeline(replace(cfg, fs_hz=float(fs_hz)))
