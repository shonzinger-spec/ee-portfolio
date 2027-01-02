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


def _solve(target_ohm: float, geometry: Geometry, name: str, bounds_mm: tuple[float, float]) -> float:
    """Bisection for the one dimension that gives the target impedance."""
    if not math.isfinite(target_ohm) or target_ohm <= 0:
        raise ValueError("target impedance must be finite and positive")
    lo, hi = bounds_mm
    if not 0 < lo < hi < math.inf:
        raise ValueError(f"{name} bounds must be positive, finite and increasing")

    def error(size: float) -> float:
        return evaluate(replace(geometry, **{f"{name}_mm": size})).characteristic_impedance_ohm - target_ohm

    at_lo, at_hi = error(lo), error(hi)
    if at_lo * at_hi > 0:
        low, high = sorted((at_lo + target_ohm, at_hi + target_ohm))
        raise ValueError(f"no {name} between {lo:g} and {hi:g} mm gives {target_ohm:g} ohm; "
                         f"this board reaches {low:.1f} to {high:.1f} ohm")
    for _ in range(200):
        middle = (lo + hi) / 2.0
        if middle in (lo, hi):
            break
        if (error(middle) > 0) == (at_lo > 0):
            lo = middle
        else:
            hi = middle
    return (lo + hi) / 2.0


def solve_width(target_ohm: float, geometry: Geometry = Geometry(),
                bounds_mm: tuple[float, float] = (0.02, 5.0)) -> float:
    return _solve(target_ohm, geometry, "width", bounds_mm)


def solve_gap(target_ohm: float, geometry: Geometry = Geometry(),
              bounds_mm: tuple[float, float] = (0.005, 5.0)) -> float:
    return _solve(target_ohm, geometry, "gap", bounds_mm)


@dataclass(frozen=True)
class Tolerances:
    """How far a made board may differ from the drawing."""
    etch_mm: float = 0.025
    permittivity: float = 0.2
    height_fraction: float = 0.10


def impedance_range(geometry: Geometry = Geometry(), tolerances: Tolerances = Tolerances()) -> tuple[float, float]:
    """Lowest and highest impedance with every tolerance at its limit.

    Etching moves both edges of the trace and of the ground, so a trace that
    comes out narrower also gets wider gaps.
    """
    t = tolerances
    if not all(math.isfinite(v) and v >= 0 for v in (t.etch_mm, t.permittivity, t.height_fraction)) or t.height_fraction >= 1:
        raise ValueError("tolerances must be finite and nonnegative")
    values = [evaluate(replace(geometry, width_mm=geometry.width_mm + e * t.etch_mm, gap_mm=geometry.gap_mm - e * t.etch_mm,
                               relative_permittivity=max(1.0, geometry.relative_permittivity + p * t.permittivity),
                               substrate_height_mm=geometry.substrate_height_mm * (1 + h * t.height_fraction))
                       ).characteristic_impedance_ohm for e in (-1, 1) for p in (-1, 1) for h in (-1, 1)]
    return min(values), max(values)
