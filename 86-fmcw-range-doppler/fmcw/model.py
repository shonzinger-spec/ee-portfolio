from __future__ import annotations

from dataclasses import dataclass
import math
import random

from .fft import fft_radix2

C_M_S = 299_792_458.0


@dataclass(frozen=True)
class Target:
    range_m: float
    closing_velocity_m_s: float
    amplitude: float


@dataclass(frozen=True)
class Config:
    carrier_hz: float = 77e9
    bandwidth_hz: float = 500e6
    chirp_duration_s: float = 40e-6
    sample_rate_hz: float = 12.8e6
    chirps: int = 128
    noise_std: float = 0.04
    seed: int = 20261212
    false_alarms_per_map: float = 0.001
    targets: tuple[Target, ...] = (
        Target(25.0, 8.0, 0.70),
        Target(52.0, -5.0, 0.45),
    )

    def validate(self) -> None:
        scalars = (self.carrier_hz, self.bandwidth_hz, self.chirp_duration_s,
                   self.sample_rate_hz, self.noise_std, self.false_alarms_per_map)
        if not all(math.isfinite(x) for x in scalars):
            raise ValueError("radar parameters must be finite")
        if self.carrier_hz <= 0 or self.bandwidth_hz <= 0 or self.chirp_duration_s <= 0 or self.sample_rate_hz <= 0:
            raise ValueError("carrier, bandwidth, chirp duration, and sample rate must be positive")
        if self.noise_std < 0 or not 0 < self.false_alarms_per_map <= 1:
            raise ValueError("noise must be nonnegative and false alarms per map in (0, 1]")
        if any(isinstance(v, bool) or not isinstance(v, int) for v in (self.chirps, self.seed)):
            raise ValueError("chirp count and seed must be whole numbers")
        if self.chirps < 2 or self.chirps & (self.chirps - 1):
            raise ValueError("chirp count must be a power of two >= 2")
        samples_float = self.sample_rate_hz * self.chirp_duration_s
        samples = round(samples_float)
        if abs(samples_float - samples) > 1e-9 or samples < 2 or samples & (samples - 1):
            raise ValueError("sample_rate * chirp_duration must be an integer power of two >= 2")
        max_range = C_M_S * self.sample_rate_hz / (4.0 * self.slope_hz_per_s)
        for target in self.targets:
            if not all(math.isfinite(v) for v in (target.range_m, target.closing_velocity_m_s, target.amplitude)):
                raise ValueError("target parameters must be finite")
            if target.range_m < 0 or target.amplitude < 0:
                raise ValueError("target range and amplitude must be nonnegative")
            beat = 2.0 * self.slope_hz_per_s * target.range_m / C_M_S
            doppler = 2.0 * target.closing_velocity_m_s / self.wavelength_m
            if beat + abs(doppler) >= self.sample_rate_hz / 2:
                raise ValueError("target beat frequency exceeds fast-time Nyquist")
            if target.range_m > max_range:
                raise ValueError("target range exceeds fast-time unambiguous range")

    @property
    def samples_per_chirp(self) -> int:
        return round(self.sample_rate_hz * self.chirp_duration_s)

    @property
    def slope_hz_per_s(self) -> float:
        return self.bandwidth_hz / self.chirp_duration_s

    @property
    def wavelength_m(self) -> float:
        return C_M_S / self.carrier_hz

    @property
    def range_resolution_m(self) -> float:
        return C_M_S / (2.0 * self.bandwidth_hz)

    @property
    def range_bin_spacing_m(self) -> float:
        return C_M_S * self.sample_rate_hz / (2.0 * self.slope_hz_per_s * self.samples_per_chirp)

    @property
    def velocity_bin_spacing_m_s(self) -> float:
        return self.wavelength_m / (2.0 * self.chirps * self.chirp_duration_s)

    @property
    def max_unambiguous_range_m(self) -> float:
        return C_M_S * self.sample_rate_hz / (4.0 * self.slope_hz_per_s)

    @property
    def max_unambiguous_velocity_m_s(self) -> float:
        return self.wavelength_m / (4.0 * self.chirp_duration_s)


def apparent_velocity(velocity_m_s: float, cfg: Config) -> float:
    """Speed the radar would show. Above the limit it folds over to the other side."""
    span = 2.0 * cfg.max_unambiguous_velocity_m_s
    return (velocity_m_s + span / 2.0) % span - span / 2.0


def hann(length: int) -> list[float]:
    if length < 2:
        return [1.0] * length
    return [0.5 - 0.5 * math.cos(2.0 * math.pi * n / (length - 1)) for n in range(length)]


def generate_dechirped_cube(cfg: Config = Config()) -> list[list[complex]]:
    """Generate ideal complex IF beat samples, not carrier-frequency RF samples."""
    cfg.validate()
    rng = random.Random(cfg.seed)
    fast_n = cfg.samples_per_chirp
    cube = [[0j for _ in range(fast_n)] for _ in range(cfg.chirps)]
    for target in cfg.targets:
        beat_hz = 2.0 * cfg.slope_hz_per_s * target.range_m / C_M_S
        doppler_hz = 2.0 * target.closing_velocity_m_s / cfg.wavelength_m
        for chirp in range(cfg.chirps):
            slow_phase = 2.0 * math.pi * doppler_hz * chirp * cfg.chirp_duration_s
            for sample in range(fast_n):
                fast_phase = 2.0 * math.pi * beat_hz * sample / cfg.sample_rate_hz
                cube[chirp][sample] += target.amplitude * complex(math.cos(fast_phase + slow_phase),
                                                                  math.sin(fast_phase + slow_phase))
    if cfg.noise_std:
        sigma = cfg.noise_std / math.sqrt(2.0)
        for chirp in range(cfg.chirps):
            for sample in range(fast_n):
                cube[chirp][sample] += complex(rng.gauss(0.0, sigma), rng.gauss(0.0, sigma))
    return cube


def range_doppler(cube: list[list[complex]], cfg: Config = Config()) -> tuple[list[float], list[float], list[list[float]]]:
    """Return range bins, fftshifted closing-velocity bins, normalized magnitudes."""
    cfg.validate()
    if len(cube) != cfg.chirps or any(len(row) != cfg.samples_per_chirp for row in cube):
        raise ValueError("IF cube dimensions do not match configuration")
    fast_win = hann(cfg.samples_per_chirp)
    slow_win = hann(cfg.chirps)
    coherent_gain = sum(fast_win) * sum(slow_win)
    range_ffts = [fft_radix2([sample * fast_win[i] for i, sample in enumerate(chirp)])
                  for chirp in cube]
    half = cfg.samples_per_chirp // 2 + 1
    matrix = [[0.0 for _ in range(cfg.chirps)] for _ in range(half)]
    for rbin in range(half):
        slow = [range_ffts[chirp][rbin] * slow_win[chirp] for chirp in range(cfg.chirps)]
        doppler_fft = fft_radix2(slow)
        for shifted in range(cfg.chirps):
            raw_index = (shifted + cfg.chirps // 2) % cfg.chirps
            matrix[rbin][shifted] = abs(doppler_fft[raw_index]) / max(coherent_gain, 1e-30)
    range_bins = [k * cfg.sample_rate_hz / cfg.samples_per_chirp * C_M_S / (2.0 * cfg.slope_hz_per_s)
                  for k in range(half)]
    doppler_hz = [(k - cfg.chirps // 2) / (cfg.chirps * cfg.chirp_duration_s) for k in range(cfg.chirps)]
    velocity_bins = [fd * cfg.wavelength_m / 2.0 for fd in doppler_hz]
    return range_bins, velocity_bins, matrix


def noise_floor(matrix: list[list[float]]) -> float:
    """Average noise power per cell, from the median so that a few targets do not disturb it."""
    powers = sorted(value * value for row in matrix[1:-1] for value in row)
    return powers[len(powers) // 2] / math.log(2.0) if powers else 0.0


def _offset(below: float, peak: float, above: float) -> float:
    """Position of the true peak between cells, for a tone seen through a Hann window."""
    if peak <= 0:
        return 0.0
    side = max(below, above) / peak
    shift = max(0.0, min(0.5, (2.0 * side - 1.0) / (1.0 + side)))
    return shift if above >= below else -shift


def _spill(offset: float) -> float:
    """Largest level, relative to its peak, that a Hann-windowed tone can have this many cells away."""
    distance = abs(offset)
    if distance < 1e-9:
        return 1.0
    if distance < 1.5:
        return abs(math.sin(math.pi * distance) / (math.pi * distance * (1.0 - distance**2))) if abs(distance - 1.0) > 1e-6 else 0.5
    return 1.0 / (math.pi * distance * (distance**2 - 1.0))


def extract_peaks(range_bins: list[float], velocity_bins: list[float], matrix: list[list[float]],
                  cfg: Config = Config(), max_peaks: int = 16) -> list[dict[str, float | int]]:
    """Find peaks that stand out from the noise, not ones that are merely strongest.

    The threshold follows from the noise level and the accepted number of false
    alarms per map. A peak must also be twice what stronger peaks spill into its cell.
    """
    cfg.validate()
    if not matrix or not matrix[0] or max_peaks <= 0:
        return []
    maximum = max(max(row) for row in matrix)
    nr, nd = len(matrix), len(matrix[0])
    cells = max(1, (nr - 2) * nd)
    threshold = math.sqrt(noise_floor(matrix) * math.log(cells / cfg.false_alarms_per_map))
    threshold = max(threshold, 1e-9 * maximum)  # rounding error is not a target
    candidates = []
    for r in range(1, nr - 1):
        for d in range(nd):
            value = matrix[r][d]
            if value >= threshold and value > 0 and all(
                    matrix[rr][dd % nd] <= value for rr in (r-1, r, r+1) for dd in (d-1, d, d+1)):
                candidates.append((value, r, d))
    candidates.sort(reverse=True)
    spacing_r = range_bins[1] - range_bins[0]
    spacing_v = velocity_bins[1] - velocity_bins[0]
    selected: list[dict[str, float | int]] = []
    found: list[tuple[float, float, float]] = []
    for value, r, d in candidates:
        spilled = sum(level * _spill(r - fr) * _spill((d - fd + nd / 2) % nd - nd / 2) for level, fr, fd in found)
        if value < 2.0 * spilled:
            continue
        fine_r = r + _offset(matrix[r-1][d], value, matrix[r+1][d])
        fine_d = d + _offset(matrix[r][(d-1) % nd], value, matrix[r][(d+1) % nd])
        level = value / (_spill(r - fine_r) * _spill(d - fine_d))
        found.append((level, fine_r, fine_d))
        selected.append({
            "range_bin": r,
            "doppler_bin": d,
            "range_m": range_bins[0] + fine_r * spacing_r,
            "closing_velocity_m_s": apparent_velocity(velocity_bins[0] + fine_d * spacing_v, cfg),
            "normalized_amplitude": level,
            "relative_level_db": 20.0 * math.log10(level / found[0][0]),
            "above_threshold_db": 20.0 * math.log10(value / threshold),
        })
        if len(selected) >= max_peaks:
            break
    return selected


def target_report(detections: list[dict[str, float | int]], cfg: Config) -> list[dict[str, object]]:
    """For each simulated target: was it found, and is the shown speed the real one?"""
    report = []
    for target in cfg.targets:
        shown = apparent_velocity(target.closing_velocity_m_s, cfg)
        span = 2.0 * cfg.max_unambiguous_velocity_m_s
        found = any(abs(float(p["range_m"]) - target.range_m) < cfg.range_resolution_m and
                    abs((float(p["closing_velocity_m_s"]) - shown + span / 2) % span - span / 2) < cfg.velocity_bin_spacing_m_s
                    for p in detections)
        report.append({**target.__dict__, "detected": found, "shown_velocity_m_s": shown,
                       "velocity_folded": abs(shown - target.closing_velocity_m_s) > 1e-9})
    return report


def simulate(cfg: Config = Config()) -> tuple[list[float], list[float], list[list[float]], list[dict[str, float | int]]]:
    cfg.validate()
    cube = generate_dechirped_cube(cfg)
    ranges, velocities, matrix = range_doppler(cube, cfg)
    detections = extract_peaks(ranges, velocities, matrix, cfg)
    return ranges, velocities, matrix, detections
