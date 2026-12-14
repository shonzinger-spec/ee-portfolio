"""Distributed-parameter (telegrapher) model of a coaxial cable.

Per-unit-length parameters for inner radius a, outer radius b,
dielectric permittivity eps = eps0*eps_r, loss tangent tan_delta:

    L' = (mu / 2 pi) * ln(b/a)                    [H/m]  (constant)
    C' = 2 pi eps / ln(b/a)                       [F/m]  (constant)
    R'(f) = skin-effect conductor resistance      [ohm/m] (see skin.py)
    G'(f) = 2 pi omega eps'' / ln(b/a),  eps'' = eps * tan_delta
                                                          [S/m]

Propagation constant and characteristic impedance:

    gamma(f) = sqrt((R' + j w L') * (G' + j w C')) = alpha + j beta
    Z0(f)    = sqrt((R' + j w L') / (G' + j w C'))

Simulated RG-58-like geometry (a=0.5 mm, b=1.75 mm, PE eps_r=2.25,
tan_delta=2e-4) -> Z0 ~ 50 ohm.
"""

from __future__ import annotations

import cmath
import math
from dataclasses import dataclass

from .skin import MU_0, conductor_R_per_m

EPS_0 = 8.8541878128e-12     # [F/m]
C_LIGHT = 299792458.0        # [m/s]


@dataclass
class Cable:
    a_m: float = 0.5e-3           # inner conductor radius
    b_m: float = 1.75e-3          # outer conductor radius
    eps_r: float = 2.25           # PE dielectric
    tan_delta: float = 2e-4       # dielectric loss tangent
    rho: float = 1.68e-8          # copper resistivity
    mu: float = MU_0

    # -- constant per-unit-length L', C' --------------------------------
    @property
    def L_per_m(self) -> float:
        return (self.mu / (2 * math.pi)) * math.log(self.b_m / self.a_m)

    @property
    def C_per_m(self) -> float:
        eps = EPS_0 * self.eps_r
        return 2 * math.pi * eps / math.log(self.b_m / self.a_m)

    # -- frequency-dependent R'(f), G'(f) --------------------------------
    def R_per_m(self, f_hz: float) -> float:
        return conductor_R_per_m(f_hz, self.a_m, self.rho, self.mu)

    def G_per_m(self, f_hz: float) -> float:
        omega = 2 * math.pi * f_hz
        eps = EPS_0 * self.eps_r
        return (2 * math.pi * omega * eps * self.tan_delta
                / math.log(self.b_m / self.a_m))

    # -- propagation ------------------------------------------------------
    def gamma(self, f_hz: float) -> complex:
        omega = 2 * math.pi * f_hz
        z = complex(self.R_per_m(f_hz), omega * self.L_per_m)
        y = complex(self.G_per_m(f_hz), omega * self.C_per_m)
        return cmath.sqrt(z * y)

    def z0(self, f_hz: float) -> complex:
        omega = 2 * math.pi * f_hz
        z = complex(self.R_per_m(f_hz), omega * self.L_per_m)
        y = complex(self.G_per_m(f_hz), omega * self.C_per_m)
        return cmath.sqrt(z / y)

    def H(self, f_hz: float, length_m: float) -> complex:
        """Transfer function exp(-gamma * l) at one frequency."""
        return cmath.exp(-self.gamma(f_hz) * length_m)


def alpha_db_per_m(cable: Cable, f_hz: float) -> float:
    """Attenuation constant in dB/m at frequency f."""
    return cable.gamma(f_hz).real * 8.685889638


def gamma(cable: Cable, f_hz: float) -> complex:
    return cable.gamma(f_hz)


def z0(cable: Cable, f_hz: float) -> complex:
    return cable.z0(f_hz)
