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
        if any(isinstance(v, bool) or not isinstance(v, int) for v in (self.elements, self.phase_bits)):
            raise ValueError("element count and phase bits must be whole numbers")
        numeric = (self.frequency_hz, self.spacing_wavelengths, self.steering_angle_deg, self.sweep_step_deg)
        if not all(math.isfinite(v) for v in numeric):
            raise ValueError("frequency, spacing, angle, and sweep step must be finite")
        if self.elements < 2 or self.frequency_hz <= 0 or self.spacing_wavelengths <= 0:
            raise ValueError("element count must be >= 2 and frequency/spacing must be positive")
        if not -89.9 <= self.steering_angle_deg <= 89.9:
            raise ValueError("steering angle must be between -89.9 and +89.9 degrees")
        if not 1 <= self.phase_bits <= 16 or not 0 < self.sweep_step_deg <= 10:
            raise ValueError("phase bits must be 1..16 and sweep step above 0 and at most 10 degrees")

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


def repeated_beam_angles(cfg: Config = Config()) -> list[float]:
    """Angles of full-strength copies of the beam (grating lobes) that the spacing allows.

    Waves add up again wherever sin(angle) differs by a multiple of wavelength/spacing.
    """
    cfg.validate()
    u0 = math.sin(math.radians(cfg.steering_angle_deg))
    period = 1.0 / cfg.spacing_wavelengths
    reach = math.ceil(2.0 / period)
    values = [u0 + k * period for k in range(-reach, reach + 1) if k]
    return [math.degrees(math.asin(u)) for u in values if abs(u) <= 1.0]


def _strongest(field_power, low: float, high: float) -> tuple[float, float]:
    """Highest point of a single peak between two limits."""
    for _ in range(60):
        third = (high - low) / 3.0
        if field_power(low + third) < field_power(high - third):
            low += third
        else:
            high -= third
    u = (low + high) / 2.0
    return u, field_power(u)


def _half_power_edge(field_power, inside: float, direction: int, step: float, half: float) -> float | None:
    """Where the beam falls to half power, or None if it runs past the end of the array."""
    outside = inside + direction * step
    while abs(outside) <= 1.0 and field_power(outside) > half:
        inside, outside = outside, outside + direction * step
    if abs(outside) > 1.0:
        outside = float(direction)
        if field_power(outside) > half:
            return None
    for _ in range(50):
        middle = (inside + outside) / 2.0
        if field_power(middle) > half:
            inside = middle
        else:
            outside = middle
    return inside


def summarize(cfg: Config = Config()) -> dict[str, object]:
    """Describe the beam, and say plainly when it is not the beam that was asked for.

    The search runs in sin(angle), where a beam has the same width at every
    steering angle, so the result does not depend on the plotted sweep step.
    """
    phases = element_phases(cfg)
    excitation = [(2.0 * math.pi * p.position_m / cfg.wavelength_m, math.radians(p.quantized_phase_deg)) for p in phases]

    def power_at(u: float) -> float:
        return abs(sum(cmath.exp(1j * (k * u + phase)) for k, phase in excitation) / cfg.elements) ** 2

    u0 = math.sin(math.radians(cfg.steering_angle_deg))
    null_width_u = 1.0 / (cfg.elements * cfg.spacing_wavelengths)
    count = max(200, math.ceil(40.0 / null_width_u))
    step = 2.0 / count
    grid = [(-1.0 + i * step, power_at(-1.0 + i * step)) for i in range(count + 1)]

    def peak_near(points: list[tuple[float, float]]) -> tuple[float, float]:
        u = max(points, key=lambda item: item[1])[0]
        return _strongest(power_at, max(-1.0, u - step), min(1.0, u + step))

    main_u, main_power = peak_near([g for g in grid if abs(g[0] - u0) <= null_width_u])
    others = [g for g in grid if abs(g[0] - u0) > null_width_u]
    other_u, other_power = peak_near(others) if others else (None, 0.0)
    if other_u is not None and abs(other_u - u0) <= null_width_u:
        other_u, other_power = max(others, key=lambda item: item[1])

    left = _half_power_edge(power_at, main_u, -1, step, main_power / 2.0)
    right = _half_power_edge(power_at, main_u, 1, step, main_power / 2.0)
    beamwidth = None if left is None or right is None else math.degrees(math.asin(right) - math.asin(left))
    other_db = 10.0 * math.log10(max(other_power, 1e-30) / main_power)
    steering_power = power_at(u0)

    warnings = []
    repeats = repeated_beam_angles(cfg)
    if repeats:
        warnings.append("spacing is too wide: full-strength copies of the beam at "
                        + ", ".join(f"{angle:.1f}" for angle in repeats) + " degrees")
    elif other_db > -0.5:
        warnings.append(f"another beam, at {math.degrees(math.asin(other_u)):.1f} degrees, is as strong as the wanted one")
    elif other_db > -10.0 and cfg.elements > 3:
        warnings.append(f"another beam, at {math.degrees(math.asin(other_u)):.1f} degrees, is only {-other_db:.1f} dB weaker")
    if beamwidth is None:
        warnings.append("the beam runs past the end of the array, so its width is not defined")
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
        "peak_angle_deg": math.degrees(math.asin(main_u)),
        "peak_steering_error_deg": math.degrees(math.asin(main_u)) - cfg.steering_angle_deg,
        "power_at_steering_angle_vs_ideal": steering_power,
        "phase_rounding_loss_db": -10.0 * math.log10(max(steering_power, 1e-30)),
        "beamwidth_3db_deg": beamwidth,
        "strongest_other_lobe_db": other_db if other_u is not None else None,
        "strongest_other_lobe_deg": math.degrees(math.asin(other_u)) if other_u is not None else None,
        "repeated_beam_angles_deg": repeats,
        "sweep_sample_count": round(180.0 / cfg.sweep_step_deg) + 1,
        "warnings": warnings,
    }
