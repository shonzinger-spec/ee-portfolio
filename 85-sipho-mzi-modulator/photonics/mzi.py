"""Mach-Zehnder interferometer modulator model.

One arm carries a phase shifter of length L driven to excess carrier
density dN(V) = C * V (linearized injection), giving

    dphi(V) = k0 * dn(dN) * L          (phase shift, rad)
    loss_dB(V) = 4.343 * dalpha(dN) * L_cm   (insertion-loss penalty)

Dynamic response: first-order carrier lifetime low-pass,

    tau * d(dN)/dt + dN = C * V(t)   =>   dN(f) = C V(f) / (1 + j 2 pi f tau)

MZI field (3 dB splitters, one modulated arm, bias phase phi_b):

    E_out = E_in/2 * (exp(j(phi_b + dphi)) * exp(-alpha L / 2) + 1)
    P_out = |E_out|^2

Chirp factor from the instantaneous frequency of the output field,
alpha_H = -2 * domega / (d ln P / dt), evaluated at quadrature bias.
"""

from __future__ import annotations

import cmath
import math
from dataclasses import dataclass

import numpy as np

from .plasma import K0, LAMBDA_M, delta_alpha_cm, delta_n


@dataclass
class MZI:
    L_m: float = 1e-3               # phase-shifter length
    C_cm3_per_V: float = 1e17       # injected carrier density per volt
    tau_s: float = 10e-9            # carrier lifetime
    bias_phase: float = math.pi / 2  # quadrature bias
    lambda_m: float = LAMBDA_M

    # -- static ----------------------------------------------------------
    def delta_N(self, V: float) -> float:
        return self.C_cm3_per_V * V

    def phase_shift(self, V: float) -> float:
        """Phase shift of the modulated arm [rad]."""
        return K0 * delta_n(self.delta_N(V)) * self.L_m

    def loss_db(self, V: float) -> float:
        """Insertion-loss penalty of the modulated arm [dB]."""
        return 4.343 * delta_alpha_cm(self.delta_N(V)) * (self.L_m * 100.0)

    def field(self, V: float, E_in: complex = 1.0 + 0j) -> complex:
        phi = self.bias_phase + self.phase_shift(V)
        a = math.exp(-self.loss_db(V) / (2 * 8.685889638))  # field amp
        return 0.5 * E_in * (cmath.exp(1j * phi) * a + 1.0)

    def power(self, V: float, P_in: float = 1.0) -> float:
        return abs(self.field(V, complex(math.sqrt(P_in)))) ** 2

    def transfer(self, V: np.ndarray, P_in: float = 1.0) -> np.ndarray:
        return np.array([self.power(float(v), P_in) for v in V])

    # -- dynamic ---------------------------------------------------------
    def carrier_filter(self, f_hz: np.ndarray) -> np.ndarray:
        """First-order low-pass transfer of the carrier density."""
        return 1.0 / (1.0 + 1j * 2 * math.pi * np.asarray(f_hz)
                      * self.tau_s)

    def rf_response(self, f_rf: float, V_bias: float, V_rf: float,
                    n: int = 4096) -> tuple[float, float]:
        """Modulation depth at RF frequency f_rf.

        V(t) = V_bias + V_rf sin(2 pi f_rf t); the carrier density (and
        hence the phase) is low-passed by tau.  Returns (modulation
        depth, mean output power fraction).
        """
        fs = max(64 * f_rf, 1e6)
        t = np.arange(n) / fs
        v = V_bias + V_rf * np.sin(2 * math.pi * f_rf * t)
        # frequency-domain carrier response
        spec = np.fft.rfft(v - V_bias)
        freqs = np.fft.rfftfreq(n, d=1.0 / fs)
        dn_ac = self.C_cm3_per_V * np.fft.irfft(spec * self.carrier_filter(freqs), n=n)
        dn = self.C_cm3_per_V * V_bias + dn_ac
        phi = self.bias_phase + K0 * np.array(
            [delta_n(x) for x in dn]) * self.L_m
        loss = np.array([4.343 * delta_alpha_cm(x) * self.L_m * 100
                         for x in dn])
        amp = np.exp(-loss / (2 * 8.685889638))
        e = 0.5 * (np.exp(1j * phi) * amp + 1.0)
        p = np.abs(e) ** 2
        return modulation_depth(p), float(p.mean())


def modulation_depth(p: np.ndarray) -> float:
    """(Pmax - Pmin) / (Pmax + Pmin) of an output power trace."""
    p = np.asarray(p, dtype=float)
    hi, lo = float(p.max()), float(p.min())
    return (hi - lo) / (hi + lo) if (hi + lo) > 0 else 0.0


def chirp_factor(phi: np.ndarray, p: np.ndarray, dt: float) -> float:
    """alpha_H = -2 * dw / (d ln P / dt) from sampled phase and power.

    dw is the instantaneous-frequency deviation -d(arg E)/dt; with a
    single modulated arm arg E = phi/2, so dw = -(1/2) dphi/dt.
    """
    dphi = np.gradient(phi, dt)
    dlnp = np.gradient(np.log(np.maximum(p, 1e-30)), dt)
    mask = np.abs(dlnp) > 1e-9
    if not np.any(mask):
        return float("nan")
    dw = -0.5 * dphi
    vals = -2.0 * dw[mask] / dlnp[mask]
    return float(np.median(vals))
