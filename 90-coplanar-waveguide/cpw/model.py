from __future__ import annotations

from dataclasses import dataclass, replace
import math

from .elliptic import elliptic_ratio

ETA0_OHM = 376.730313668


@dataclass(frozen=True)
class Geometry:
    width_mm: float = 0.67
    gap_mm: float = 0.20
    substrate_height_mm: float = 0.50
    relative_permittivity: float = 4.2
    copper_thickness_mm: float = 0.035
    coplanar_ground_width_mm: float = 5.0

    def validate(self) -> None:
        values = (self.width_mm, self.gap_mm, self.substrate_height_mm,
                  self.relative_permittivity, self.copper_thickness_mm,
                  self.coplanar_ground_width_mm)
        if not all(math.isfinite(v) for v in values):
            raise ValueError("geometry inputs must be finite")
        if (self.width_mm <= 0 or self.gap_mm <= 0 or self.substrate_height_mm <= 0
                or self.relative_permittivity < 1 or self.copper_thickness_mm < 0
                or self.coplanar_ground_width_mm <= 0):
            raise ValueError("width, gap, substrate, and ground width must be positive; er >= 1; thickness >= 0")


@dataclass(frozen=True)
class Result:
    characteristic_impedance_ohm: float
    effective_permittivity: float
    air_modulus: float
    backed_modulus: float
    air_capacitance_ratio: float
    dielectric_capacitance_ratio: float
    sidewall_correction: float


def evaluate(geometry: Geometry = Geometry()) -> Result:
    """Quasi-static conductor-backed CPW calculation with first-order sidewall correction.

    Geometric formula follows the Ghione-Naldi conductor-backed mapping. The finite
    coplanar ground-width modulus and thickness term are first-order corrections;
    wide grounds and a via-stitch between top/bottom ground are assumed.
    """
    geometry.validate()
    w, g, h = geometry.width_mm, geometry.gap_mm, geometry.substrate_height_mm
    k_inf = w / (w + 2.0 * g)
    k2 = (w + 2.0 * g) / (w + 2.0 * g + 2.0 * geometry.coplanar_ground_width_mm)
    k0 = k_inf * math.sqrt((1.0 - k2*k2) / (1.0 - k_inf*k_inf*k2*k2))
    k3 = math.tanh(math.pi * w / (4.0*h)) / math.tanh(math.pi * (w + 2.0*g) / (4.0*h))
    if not 0 < k0 < 1 or not 0 < k3 < 1:
        raise ValueError("geometry maps outside the valid elliptic-modulus range")
    q0 = elliptic_ratio(k0)
    q3 = elliptic_ratio(k3)
    d = geometry.copper_thickness_mm / g
    denominator = q0 + q3 + d
    epsilon_eff = (q0 + geometry.relative_permittivity*q3 + d) / denominator
    z_air = (ETA0_OHM / 2.0) / denominator
    z0 = z_air / math.sqrt(epsilon_eff)
    return Result(z0, epsilon_eff, k0, k3, q0, q3, d)


def solve_width(target_ohm: float, geometry: Geometry = Geometry(),
                bounds_mm: tuple[float, float] = (0.02, 5.0), tolerance_ohm: float = 1e-8,
                max_iterations: int = 120) -> float:
    if not math.isfinite(target_ohm) or target_ohm <= 0:
        raise ValueError("target impedance must be finite and positive")
    lo, hi = bounds_mm
    if not 0 < lo < hi:
        raise ValueError("width bounds must be positive and increasing")
    f_lo = evaluate(replace(geometry, width_mm=lo)).characteristic_impedance_ohm - target_ohm
    f_hi = evaluate(replace(geometry, width_mm=hi)).characteristic_impedance_ohm - target_ohm
    if f_lo == 0:
        return lo
    if f_hi == 0:
        return hi
    if f_lo * f_hi > 0:
        raise ValueError("target is not bracketed by the supplied width bounds")
    for _ in range(max_iterations):
        mid = (lo + hi) / 2.0
        f_mid = evaluate(replace(geometry, width_mm=mid)).characteristic_impedance_ohm - target_ohm
        if abs(f_mid) <= tolerance_ohm or hi - lo < 1e-12:
            return mid
        if f_lo * f_mid <= 0:
            hi, f_hi = mid, f_mid
        else:
            lo, f_lo = mid, f_mid
    raise ArithmeticError("width bisection did not converge")


def solve_gap(target_ohm: float, geometry: Geometry = Geometry(),
              bounds_mm: tuple[float, float] = (0.005, 5.0), tolerance_ohm: float = 1e-8,
              max_iterations: int = 120) -> float:
    if not math.isfinite(target_ohm) or target_ohm <= 0:
        raise ValueError("target impedance must be finite and positive")
    lo, hi = bounds_mm
    if not 0 < lo < hi:
        raise ValueError("gap bounds must be positive and increasing")
    f_lo = evaluate(replace(geometry, gap_mm=lo)).characteristic_impedance_ohm - target_ohm
    f_hi = evaluate(replace(geometry, gap_mm=hi)).characteristic_impedance_ohm - target_ohm
    if f_lo == 0:
        return lo
    if f_hi == 0:
        return hi
    if f_lo * f_hi > 0:
        raise ValueError("target is not bracketed by the supplied gap bounds")
    for _ in range(max_iterations):
        mid = (lo + hi) / 2.0
        f_mid = evaluate(replace(geometry, gap_mm=mid)).characteristic_impedance_ohm - target_ohm
        if abs(f_mid) <= tolerance_ohm or hi - lo < 1e-12:
            return mid
        if f_lo * f_mid <= 0:
            hi, f_hi = mid, f_mid
        else:
            lo, f_lo = mid, f_mid
    raise ArithmeticError("gap bisection did not converge")
