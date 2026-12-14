"""Carrier-plasma dispersion in silicon (Soref & Bennett 1991 model).

For an injected excess carrier density dN [cm^-3]:

    dn   = -(8.8e-22 * dN + 8.5e-18 * dN^0.8)      (dimensionless)
    dalpha = 8.5e-18 * dN + 6.2e-18 * dN^0.8        [cm^-1]

The Henry (chirp) factor of the material follows from the ratio:

    alpha_H = -2 * (d dalpha / dn) * (1 / k0)... here computed directly
    as alpha_H = 2 * dalpha / (k0 * |dn|) with k0 = 2 pi / lambda.

Simulated constants (1550 nm); not a measurement of a real PDK.
"""

from __future__ import annotations

import math

LAMBDA_M = 1550e-9
K0 = 2.0 * math.pi / LAMBDA_M


def delta_n(delta_N_cm3: float) -> float:
    """Refractive-index change at 1550 nm (negative for injection).

    The Soref-Bennett power law is defined for dN > 0; depletion
    (dN < 0) is extended as an odd function so the model stays real.
    """
    d = float(delta_N_cm3)
    a = abs(d)
    return -math.copysign(8.8e-22 * a + 8.5e-18 * a ** 0.8, d) if d else 0.0


def delta_alpha_cm(delta_N_cm3: float) -> float:
    """Absorption change [cm^-1] (positive = more loss for injection)."""
    d = float(delta_N_cm3)
    a = abs(d)
    return math.copysign(8.5e-18 * a + 6.2e-18 * a ** 0.8, d) if d else 0.0


def henry_factor(delta_N_cm3: float, lambda_m: float = LAMBDA_M) -> float:
    """Material chirp (Henry) factor at the given carrier density."""
    k0 = 2.0 * math.pi / lambda_m
    dn = delta_n(delta_N_cm3)
    da = delta_alpha_cm(delta_N_cm3)
    return 2.0 * da / (k0 * abs(dn))
