"""Fault calculations on the sequence Zbus networks.

  3-phase fault at bus k:   I"k = c * Un / (sqrt(3) * |Z1_kk|)
  line-to-ground at bus k:  Ik1 = sqrt(3) * c * Un / |Z1_kk + Z2_kk + Z0_kk|
  asymmetrical peak:        ip  = kappa * sqrt(2) * I"k,
                            kappa = 1.02 + 0.98 * exp(-3 R/X)
"""

from __future__ import annotations

import math

import numpy as np

from .network import C_MAX, UN


def three_phase(zbus1, k: int, un: float = UN, c: float = C_MAX) -> float:
    zkk = zbus1[k, k]
    return c * un / (math.sqrt(3.0) * abs(zkk))


def slg(zbus1, zbus2, zbus0, k: int, un: float = UN,
        c: float = C_MAX) -> float:
    ztot = zbus1[k, k] + zbus2[k, k] + zbus0[k, k]
    return math.sqrt(3.0) * c * un / abs(ztot)


def rx_ratio(zbus1, k: int) -> float:
    z = zbus1[k, k]
    return z.real / z.imag if z.imag != 0 else math.inf


def peak_asym(ik: float, rx: float) -> tuple:
    """Returns (ip, kappa)."""
    kappa = 1.02 + 0.98 * math.exp(-3.0 * rx)
    return kappa * math.sqrt(2.0) * ik, kappa


def evaluate_breakers(faults: dict, breakers: dict) -> list:
    """faults: bus -> I"k [A]; breakers: bus -> AIC rating [A].
    Returns list of violation strings (empty = all safe)."""
    v = []
    for bus, aic in breakers.items():
        ik = faults[bus]
        if ik > aic:
            v.append(f"{bus}: I\"k {ik/1e3:.1f} kA exceeds AIC "
                     f"{aic/1e3:.0f} kA")
    return v
