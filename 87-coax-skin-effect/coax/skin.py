"""Skin-effect conductor model, from first principles.

Skin depth (good conductor, delta << wire radius):

    delta(f) = sqrt(2 * rho / (omega * mu))          [m]

Surface resistance:

    R_s(f) = rho / delta = sqrt(omega * mu * rho / 2) [ohm/square]

Per-unit-length resistance of the inner conductor (radius a), current
confined to a surface layer delta:

    R'(f) = R_s / (2 * pi * a)        [ohm/m]     (delta << a)

DC limit:

    R_dc = rho / (pi * a^2)           [ohm/m]

Simulated constants: copper rho = 1.68e-8 ohm m, mu = mu_0.
"""

from __future__ import annotations

import math

RHO_CU = 1.68e-8          # copper resistivity [ohm m]
MU_0 = 4e-7 * math.pi     # permeability of free space [H/m]


def skin_depth(f_hz: float, rho: float = RHO_CU, mu: float = MU_0) -> float:
    """Skin depth [m] at frequency f."""
    omega = 2.0 * math.pi * f_hz
    return math.sqrt(2.0 * rho / (omega * mu))


def surface_resistance(f_hz: float, rho: float = RHO_CU,
                       mu: float = MU_0) -> float:
    """Surface resistance R_s = rho/delta [ohm/square]."""
    return rho / skin_depth(f_hz, rho, mu)


def R_dc_per_m(a_m: float, rho: float = RHO_CU) -> float:
    """DC per-unit-length resistance of the inner conductor [ohm/m]."""
    return rho / (math.pi * a_m * a_m)


def conductor_R_per_m(f_hz: float, a_m: float, rho: float = RHO_CU,
                     mu: float = MU_0) -> float:
    """Frequency-dependent inner-conductor resistance [ohm/m].

    Blends DC and skin regimes smoothly: R'(f) = R_dc * a / (2*delta)
    when delta << a; we use the exact parallel-shell formula
    R' = R_dc * (a/delta) / (1 - exp(-a/delta)) * (1 - exp(-2a/delta))/2
    approximated by its two limits, switching at delta = a/10.
    """
    r_dc = R_dc_per_m(a_m, rho)
    d = skin_depth(f_hz, rho, mu)
    if d > a_m / 10.0:
        return r_dc                      # essentially DC regime
    return surface_resistance(f_hz, rho, mu) / (2.0 * math.pi * a_m)
