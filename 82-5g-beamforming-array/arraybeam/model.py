from __future__ import annotations

from dataclasses import dataclass
import cmath
import math

C_M_S = 299_792_458.0


@dataclass(frozen=True)
class Config:
    elements: int = 64
    frequency_hz: float = 28e9
    spacing_wavelengths: float = 0.5
    steering_angle_deg: float = 45.0
    phase_bits: int = 9
    sweep_step_deg: float = 0.1

    def validate(self) -> None:
        numeric = (self.frequency_hz, self.spacing_wavelengths, self.steering_angle_deg, self.sweep_step_deg)
        if not all(math.isfinite(v) for v in numeric):
            raise ValueError("frequency, spacing, angle, and sweep step must be finite")
        if self.elements < 2 or self.frequency_hz <= 0 or self.spacing_wavelengths <= 0:
            raise ValueError("element count must be >= 2 and frequency/spacing must be positive")
        if not -89.9 <= self.steering_angle_deg <= 89.9:
            raise ValueError("steering angle must be between -89.9 and +89.9 degrees")
        if not 1 <= self.phase_bits <= 16 or self.sweep_step_deg <= 0:
            raise ValueError("phase bits must be 1..16 and sweep step positive")

    @property
    def wavelength_m(self) -> float:
        return C_M_S / self.frequency_hz

    @property
    def phase_step_deg(self) -> float:
        return 360.0 / (1 << self.phase_bits)


@dataclass(frozen=True)
class ElementPhase:
    index: int
    position_m: float
    continuous_phase_deg: float
    quantized_phase_deg: float
    phase_error_deg: float
    equivalent_relative_delay_s: float


def _wrap_signed(degrees: float) -> float:
    return (degrees + 180.0) % 360.0 - 180.0


def element_phases(cfg: Config = Config()) -> list[ElementPhase]:
    cfg.validate()
    center = (cfg.elements - 1) / 2
    wavelength = cfg.wavelength_m
    scan_sine = math.sin(math.radians(cfg.steering_angle_deg))
    levels = 1 << cfg.phase_bits
    step = 360.0 / levels
    result = []
    for index in range(cfg.elements):
        position_m = (index - center) * cfg.spacing_wavelengths * wavelength
        # Array axis is x; broadside is 0 degrees. The transmitted field term is
        # exp(+j k x sin(theta)); this excitation cancels it at the scan angle.
        phase_deg = -360.0 * (position_m / wavelength) * scan_sine
        command = (round((phase_deg % 360.0) / step) % levels) * step
        delay = position_m * scan_sine / C_M_S
        result.append(ElementPhase(index, position_m, phase_deg, command,
                                   _wrap_signed(command - phase_deg), delay))
    return result


def array_factor_power(theta_deg: float, azimuth_deg: float = 0.0,
                       cfg: Config = Config(), phases: list[ElementPhase] | None = None) -> float:
    cfg.validate()
    if not math.isfinite(theta_deg) or not math.isfinite(azimuth_deg):
        raise ValueError("angles must be finite")
    phases = phases if phases is not None else element_phases(cfg)
    direction_cosine_x = math.sin(math.radians(theta_deg)) * math.cos(math.radians(azimuth_deg))
    field = 0j
    for p in phases:
        position_wavelengths = p.position_m / cfg.wavelength_m
        propagation_phase = 2.0 * math.pi * position_wavelengths * direction_cosine_x
        excitation_phase = math.radians(p.quantized_phase_deg)
        field += cmath.exp(1j * (propagation_phase + excitation_phase))
    return abs(field / cfg.elements) ** 2


def sample_principal_plane(cfg: Config = Config()) -> list[tuple[float, float]]:
    cfg.validate()
    count = round(180.0 / cfg.sweep_step_deg)
    phases = element_phases(cfg)
    raw = [(-90.0 + i * 180.0 / count,
            array_factor_power(-90.0 + i * 180.0 / count, cfg=cfg, phases=phases))
           for i in range(count + 1)]
    peak = max(power for _, power in raw)
    return [(angle, power / max(peak, 1e-30)) for angle, power in raw]


def summarize(cfg: Config = Config()) -> dict[str, float | int]:
    phases = element_phases(cfg)
    pattern = sample_principal_plane(cfg)
    peak_index = max(range(len(pattern)), key=lambda i: pattern[i][1])
    peak_angle, peak_power = pattern[peak_index]
    half = 0.5
    lo = peak_index
    hi = peak_index
    while lo > 0 and pattern[lo - 1][1] >= half:
        lo -= 1
    while hi + 1 < len(pattern) and pattern[hi + 1][1] >= half:
        hi += 1
    beamwidth = pattern[hi][0] - pattern[lo][0]
    # Exclude the approximate first-null region in direction-cosine coordinates.
    u0 = math.sin(math.radians(cfg.steering_angle_deg))
    null_width_u = 1.0 / (cfg.elements * cfg.spacing_wavelengths)
    sidelobes = [power for angle, power in pattern
                 if abs(math.sin(math.radians(angle)) - u0) > null_width_u]
    max_sidelobe = max(sidelobes, default=0.0)
    return {
        "elements": cfg.elements,
        "frequency_hz": cfg.frequency_hz,
        "wavelength_m": cfg.wavelength_m,
        "spacing_m": cfg.spacing_wavelengths * cfg.wavelength_m,
        "spacing_wavelengths": cfg.spacing_wavelengths,
        "steering_angle_deg": cfg.steering_angle_deg,
        "phase_bits": cfg.phase_bits,
        "phase_step_deg": cfg.phase_step_deg,
        "max_abs_phase_quantization_error_deg": max(abs(p.phase_error_deg) for p in phases),
        "max_abs_equivalent_relative_delay_s": max(abs(p.equivalent_relative_delay_s) for p in phases),
        "peak_angle_deg": peak_angle,
        "peak_steering_error_deg": peak_angle - cfg.steering_angle_deg,
        "normalized_peak_power": peak_power,
        "sampled_3db_beamwidth_deg": beamwidth,
        "max_sidelobe_db_vs_sampled_peak": 10.0 * math.log10(max(max_sidelobe, 1e-30)),
        "sample_count": len(pattern),
    }
