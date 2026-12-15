"""Synthetic continuous-phase 2-FSK transmitter and batch I/Q receiver."""
from dataclasses import dataclass
import math

import numpy as np


PREAMBLE = np.array([1, 0] * 8, dtype=np.uint8)
SYNC = np.array([1, 1, 1, 0, 0, 1, 0, 1], dtype=np.uint8)
MAX_PAYLOAD_BYTES = 255
CARRIER_PLL_KP = 0.02
CARRIER_PLL_KI = 0.15


@dataclass(frozen=True)
class Config:
    sample_rate_hz: float = 96_000.0
    symbol_rate_hz: float = 1_200.0
    deviation_hz: float = 2_400.0

    def __post_init__(self):
        values = (self.sample_rate_hz, self.symbol_rate_hz, self.deviation_hz)
        if not all(math.isfinite(float(value)) for value in values):
            raise ValueError("rates must be finite")
        if self.sample_rate_hz <= 0 or self.symbol_rate_hz <= 0 or self.deviation_hz <= 0:
            raise ValueError("sample rate, symbol rate and deviation must be positive")
        # Keep both tones inside Nyquist and require enough samples for the timing search.
        if self.deviation_hz >= self.sample_rate_hz / 2:
            raise ValueError("FSK deviation must be below Nyquist")
        _ = self.samples_per_symbol

    @property
    def samples_per_symbol(self) -> int:
        ratio = self.sample_rate_hz / self.symbol_rate_hz
        if abs(ratio - round(ratio)) > 1e-9 or ratio < 8:
            raise ValueError("sample rate must be an integer multiple of symbol rate >= 8")
        return int(round(ratio))


def make_frame(payload: bytes) -> np.ndarray:
    """Return preamble + sync + length/payload/16-bit additive-checksum bits."""
    payload = bytes(payload)
    if len(payload) > MAX_PAYLOAD_BYTES:
        raise ValueError("payload length must fit one byte")
    body = bytes([len(payload)]) + payload
    checksum = sum(body) & 0xFFFF
    protected = body + checksum.to_bytes(2, "big")
    bits = np.unpackbits(np.frombuffer(protected, dtype=np.uint8))
    return np.concatenate((PREAMBLE, SYNC, bits)).astype(np.uint8)


def transmit(
    bits,
    config: Config = Config(),
    carrier_offset_hz: float = 0.0,
    initial_phase_rad: float = 0.0,
    timing_offset_samples: int = 0,
    snr_db: float = 30.0,
    seed: int = 1,
    carrier_drift_hz_per_symbol: float = 0.0,
) -> np.ndarray:
    """Generate continuous-phase complex baseband samples plus seeded AWGN."""
    sps = config.samples_per_symbol
    if (not math.isfinite(float(carrier_offset_hz)) or
            not math.isfinite(float(carrier_drift_hz_per_symbol)) or
            not math.isfinite(float(initial_phase_rad))):
        raise ValueError("carrier offset, drift and phase must be finite")
    if not math.isfinite(float(snr_db)):
        raise ValueError("SNR must be finite")
    if not isinstance(timing_offset_samples, (int, np.integer)) or not 0 <= timing_offset_samples < sps:
        raise ValueError("timing offset outside symbol")
    bits = np.asarray(bits)
    if bits.ndim != 1 or not np.isin(bits, (0, 1)).all():
        raise ValueError("bits must be a one-dimensional binary vector")
    if bits.size == 0:
        raise ValueError("at least one bit is required")

    tone_sign = 2.0 * bits.astype(float) - 1.0
    carrier = carrier_offset_hz + carrier_drift_hz_per_symbol * np.arange(bits.size)
    frequency = carrier + tone_sign * config.deviation_hz
    if np.any(np.abs(frequency) >= config.sample_rate_hz / 2):
        raise ValueError("carrier plus FSK deviation must fit inside Nyquist")
    phase = initial_phase_rad + np.cumsum(2.0 * np.pi * np.repeat(frequency, sps) / config.sample_rate_hz)
    signal = np.exp(1j * phase)
    signal = np.concatenate((np.zeros(timing_offset_samples, dtype=complex), signal,
                             np.zeros(sps, dtype=complex)))
    rng = np.random.default_rng(seed)
    noise_power = 10.0 ** (-snr_db / 10.0)
    noise = np.sqrt(noise_power / 2.0) * (
        rng.normal(size=len(signal)) + 1j * rng.normal(size=len(signal))
    )
    return signal + noise


def _mean_frequency(block: np.ndarray, sample_rate_hz: float) -> float:
    """Mean differential-phase frequency over nonzero adjacent samples."""
    if block.size < 2:
        return 0.0
    differential = block[1:] * np.conj(block[:-1])
    usable = (np.abs(block[1:]) > 1e-12) & (np.abs(block[:-1]) > 1e-12)
    if not np.any(usable):
        return 0.0
    return float(np.mean(np.angle(differential[usable])) * sample_rate_hz / (2.0 * np.pi))


def _acquire(iq: np.ndarray, config: Config):
    """Preamble-only timing/CFO acquisition using known symbols and tone filters."""
    sps = config.samples_per_symbol
    x = np.asarray(iq, dtype=complex)
    if x.ndim != 1 or not np.isfinite(x).all():
        raise ValueError("I/Q input must be a finite one-dimensional vector")
    minimum = sps * (len(PREAMBLE) + len(SYNC))
    if len(x) < minimum:
        return None

    signs = 2.0 * PREAMBLE.astype(float) - 1.0
    sample_time = np.arange(sps, dtype=float) / config.sample_rate_hz
    plus_tone = np.exp(1j * 2.0 * np.pi * config.deviation_hz * sample_time)
    minus_tone = np.exp(-1j * 2.0 * np.pi * config.deviation_hz * sample_time)
    best = None
    for timing in range(sps):
        if timing + len(PREAMBLE) * sps > len(x):
            continue
        blocks = x[timing:timing + len(PREAMBLE) * sps].reshape(len(PREAMBLE), sps)
        measured = np.array([_mean_frequency(row, config.sample_rate_hz) for row in blocks])
        cfo = float(np.mean(measured - signs * config.deviation_hz))
        nco_index = timing + np.arange(len(PREAMBLE) * sps)
        downconverted = blocks * np.exp(-1j * 2.0 * np.pi * cfo * nco_index.reshape(-1, sps) /
                                        config.sample_rate_hz)
        metric = np.empty(len(PREAMBLE), dtype=float)
        for k, row in enumerate(downconverted):
            corr_plus = np.vdot(plus_tone, row)
            corr_minus = np.vdot(minus_tone, row)
            metric[k] = (abs(corr_plus) ** 2 - abs(corr_minus) ** 2) / (sps * sps)
        score = float(np.mean(signs * metric))
        if best is None or score > best[0]:
            best = (score, timing, cfo)
    return best


def _track_and_demod(iq: np.ndarray, timing: int, initial_cfo: float, config: Config):
    """NCO DDC, two-tone matched filters, and a causal decision-directed PLL."""
    sps = config.samples_per_symbol
    sample_time = np.arange(sps, dtype=float) / config.sample_rate_hz
    plus_tone = np.exp(1j * 2.0 * np.pi * config.deviation_hz * sample_time)
    minus_tone = np.exp(-1j * 2.0 * np.pi * config.deviation_hz * sample_time)
    count = (len(iq) - timing) // sps
    decisions = np.empty(count, dtype=np.uint8)
    cfo_trace = np.empty(count, dtype=float)
    cfo_est = float(initial_cfo)
    nco_phase = 0.0
    for k in range(count):
        start = timing + k * sps
        block = iq[start:start + sps]
        local_time = np.arange(sps, dtype=float) / config.sample_rate_hz
        correction = np.exp(-1j * (nco_phase + 2.0 * np.pi * cfo_est * local_time))
        baseband = block * correction
        plus = np.vdot(plus_tone, baseband)
        minus = np.vdot(minus_tone, baseband)
        decisions[k] = abs(plus) ** 2 > abs(minus) ** 2

        # Frequency discriminator error uses only this symbol and its current decision.
        measured = _mean_frequency(block, config.sample_rate_hz)
        expected_tone = (2.0 * float(decisions[k]) - 1.0) * config.deviation_hz
        residual = measured - expected_tone - cfo_est
        phase_error = 2.0 * np.pi * residual * sps / config.sample_rate_hz
        # Type-II loop: proportional phase correction plus integrated frequency correction.
        max_cfo = config.sample_rate_hz / 2.0 - config.deviation_hz - 1e-9
        cfo_est = float(np.clip(cfo_est + CARRIER_PLL_KI * residual, -max_cfo, max_cfo))
        cfo_trace[k] = cfo_est
        nco_phase = (nco_phase + 2.0 * np.pi * cfo_est * sps / config.sample_rate_hz +
                     CARRIER_PLL_KP * phase_error) % (2.0 * np.pi)
    return decisions, cfo_trace


def receive(iq, config: Config = Config()):
    """Acquire a frame and demodulate it with DDC, matched filters, and a PLL.

    Timing and coarse carrier frequency are acquired from the known alternating
    preamble. The subsequent symbol-by-symbol frequency loop is causal. The
    returned block is still processed offline and does not model clock drift.
    """
    try:
        x = np.asarray(iq, dtype=complex)
    except (TypeError, ValueError):
        return {"status": "invalid_iq", "bits": np.array([], dtype=np.uint8)}
    minimum = config.samples_per_symbol * (len(PREAMBLE) + len(SYNC))
    if x.ndim != 1 or not np.isfinite(x).all():
        return {"status": "invalid_iq", "bits": np.array([], dtype=np.uint8)}
    if len(x) < minimum:
        return {"status": "short_frame", "bits": np.array([], dtype=np.uint8)}
    acquisition = _acquire(x, config)
    if acquisition is None:
        return {"status": "short_frame", "bits": np.array([], dtype=np.uint8)}
    _, timing, initial_cfo = acquisition
    if abs(initial_cfo) + config.deviation_hz >= config.sample_rate_hz / 2:
        return {"status": "carrier_out_of_range", "bits": np.array([], dtype=np.uint8),
                "initial_cfo_hz": initial_cfo, "timing_offset_samples": timing}
    hard, cfo_trace = _track_and_demod(x, timing, initial_cfo, config)

    sync_word = np.concatenate((PREAMBLE, SYNC))
    if len(hard) < len(sync_word):
        return {"status": "sync_not_found", "bits": hard, "cfo_hz": initial_cfo,
                "timing_offset_samples": timing, "cfo_trace_hz": cfo_trace}
    candidates = []
    for start in range(len(hard) - len(sync_word) + 1):
        distance = int(np.count_nonzero(hard[start:start + len(sync_word)] != sync_word))
        candidates.append((distance, start))
    distance, start = min(candidates)
    sync_pos = start + len(sync_word) if distance <= 2 else -1
    metadata = {"bits": hard, "initial_cfo_hz": initial_cfo,
                "timing_offset_samples": timing,
                "sync_distance": distance, "cfo_trace_hz": cfo_trace}
    if sync_pos < 0:
        return {"status": "sync_not_found", **metadata}
    body = hard[sync_pos:]
    if len(body) < 8:
        return {"status": "short_frame", **metadata}
    payload_len = int(np.packbits(body[:8])[0])
    needed = (1 + payload_len + 2) * 8
    if len(body) < needed:
        return {"status": "short_frame", **metadata}
    raw = np.packbits(body[:needed]).tobytes()
    payload = raw[1:1 + payload_len]
    received_checksum = int.from_bytes(raw[-2:], "big")
    valid = (sum(raw[:-2]) & 0xFFFF) == received_checksum
    frame_end = min(len(cfo_trace) - 1, sync_pos + needed - 1)
    metadata["cfo_hz"] = float(cfo_trace[frame_end])
    if not valid:
        return {"status": "checksum_error", **metadata}
    return {"status": "ok", "payload": payload, **metadata}
