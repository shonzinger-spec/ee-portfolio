"""Microstrip line model: quasi-static Z0 and effective permittivity
(Hammerstad equations) plus a simplified Kirschning-Jansen-style
dispersion for the GHz sweep.  Simulated FR4-like substrate.
"""

from __future__ import annotations

import math

EPS_0 = 8.8541878128e-12
C_LIGHT = 299792458.0


def eps_eff(w_m: float, h_m: float, eps_r: float) -> float:
    """Quasi-static effective permittivity (Hammerstad)."""
    u = w_m / h_m
    return (eps_r + 1) / 2 + (eps_r - 1) / 2 / math.sqrt(1 + 12 / u)


def z0_microstrip(w_m: float, h_m: float, eps_r: float) -> float:
    """Quasi-static characteristic impedance (Hammerstad) [ohm]."""
    u = w_m / h_m
    ee = eps_eff(w_m, h_m, eps_r)
    if u <= 1.0:
        return 60 / math.sqrt(ee) * math.log(8 / u + u / 4)
    return (120 * math.pi / math.sqrt(ee)
            / (u + 1.393 + 0.667 * math.log(u + 1.444)))


def eps_eff_f(f_hz: float, w_m: float, h_m: float, eps_r: float,
              h_m_ref: float = 0.635e-3) -> float:
    """Frequency-dependent effective permittivity (simplified
    Kirschning-Jansen): approaches eps_eff at DC and eps_r at high f.

    eps_eff(f) = eps_r - (eps_r - eps_eff) / (1 + (f/f_50)^1.8)
    with f_50 = 0.3 * c / (h * sqrt(eps_r - 1))-ish scaling (disclosed
    simplification of the KJ formula).
    """
    ee0 = eps_eff(w_m, h_m, eps_r)
    f50 = 0.6 * C_LIGHT / (h_m_ref * math.sqrt(eps_r - 1)) / 10
    return eps_r - (eps_r - ee0) / (1 + (f_hz / f50) ** 1.8)
