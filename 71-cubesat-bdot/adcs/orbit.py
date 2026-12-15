"""Circular LEO orbit and tilted-dipole geomagnetic field (ECI).

Disclosed simulation model:
  orbit: circular, radius r0, angular rate n = sqrt(mu/r0^3), in the
         equatorial plane (argument of latitude = n t).
  field: Earth dipole m tilted 11.5 deg from the spin axis:
         B(r) = (mu0/4pi) * [3 (m.r_hat) r_hat - m] / r^3
         with mu0/4pi * |m| = 7.94e15 T m^3 (gives 3.12e-5 T at the
         magnetic equator on the surface).
"""

from __future__ import annotations

import math

import numpy as np

MU_EARTH = 3.986004418e14       # m^3/s^2
R_EARTH = 6.371e6               # m
MU0_4PI_M = 7.94e15             # T m^3  (dipole moment * mu0/4pi)
TILT = math.radians(11.5)

M_DIPOLE = np.array([math.sin(TILT), 0.0, math.cos(TILT)])  # ECI, z = spin axis


def orbit_state(t: float, r0: float = R_EARTH + 500e3):
    """Position/velocity on a circular equatorial orbit at time t."""
    n = math.sqrt(MU_EARTH / r0 ** 3)
    th = n * t
    r = r0 * np.array([math.cos(th), math.sin(th), 0.0])
    v = r0 * n * np.array([-math.sin(th), math.cos(th), 0.0])
    return r, v, n


def dipole_field_eci(r: np.ndarray) -> np.ndarray:
    """Geomagnetic field [T] at ECI position r (tilted dipole model):
    B = (mu0/4pi) [3 (m.r_hat) r_hat - m] / r^3, m = unit dipole."""
    rn = np.linalg.norm(r)
    rhat = r / rn
    return (MU0_4PI_M / rn ** 3) * \
        (3.0 * np.dot(M_DIPOLE, rhat) * rhat - M_DIPOLE)
