"""Directional coupler: even/odd-mode S-parameters vs frequency.

A symmetric parallel-line coupler (backward-wave, TEM approximation on
the dispersive microstrip) of physical length l.  Port numbering:
1 = input (line A, z=0), 2 = through (line A, z=l),
3 = isolated (line B, z=l), 4 = coupled (line B, z=0).

Even/odd mode analysis: each mode m in {e, o} is a single line of
impedance Z0m and electrical length theta(f) = 2 pi f l sqrt(ee(f))/c.
Its 2-port S-params (reference Z0) are

    S11m = (A + B/Z0 - C Z0 - D) / den,  S21m = 2 / den,
    den  = A + B/Z0 + C Z0 + D

with [A B; C D] the line ABCD [cos, j Z0m sin; j sin/Z0m, cos].
The 4-port S-params combine as

    S11 = (S11e + S11o)/2   S21 = (S21e + S21o)/2
    S31 = (S21e - S21o)/2   S41 = (S11e - S11o)/2

At the design frequency (theta = pi/2) this gives S11 = S31 = 0,
|S41| = C, |S21| = sqrt(1 - C^2) with the voltage coupling
C = (Z0e - Z0o)/(Z0e + Z0o).
"""

from __future__ import annotations

import cmath
import math
from dataclasses import dataclass

from .microstrip import C_LIGHT, eps_eff_f


@dataclass
class Coupler:
    z0: float = 50.0              # system/port impedance [ohm]
    coupling: float = 0.3162      # voltage coupling C (10 dB)
    length_m: float = 0.0         # set from design frequency
    w_m: float = 0.6e-3           # trace width (for dispersion)
    h_m: float = 0.635e-3         # substrate height
    eps_r: float = 4.4            # FR4-like

    def __post_init__(self):
        # Z0 = sqrt(Z0e*Z0o) and C = (Z0e-Z0o)/(Z0e+Z0o)  =>
        self.z0e = self.z0 * math.sqrt((1 + self.coupling)
                                       / (1 - self.coupling))
        self.z0o = self.z0 * math.sqrt((1 - self.coupling)
                                       / (1 + self.coupling))
        if self.length_m == 0.0:
            # quarter wave at design frequency 5 GHz (quasi-static)
            ee = eps_eff_f(5e9, self.w_m, self.h_m, self.eps_r, self.h_m)
            self.length_m = C_LIGHT / (4 * 5e9 * math.sqrt(ee))

    def theta(self, f_hz: float) -> float:
        ee = eps_eff_f(f_hz, self.w_m, self.h_m, self.eps_r, self.h_m)
        return 2 * math.pi * f_hz * self.length_m * math.sqrt(ee) / C_LIGHT

    def _mode_s(self, z0m: float, theta: float):
        """2-port S of one mode line with reference self.z0."""
        c, s = math.cos(theta), math.sin(theta)
        a, b = c, 1j * z0m * s
        cc, d = 1j * s / z0m, c
        z0 = self.z0
        den = a + b / z0 + cc * z0 + d
        s11 = (a + b / z0 - cc * z0 - d) / den
        s21 = 2 / den
        return s11, s21

    def s(self, f_hz: float) -> dict:
        th = self.theta(f_hz)
        s11e, s21e = self._mode_s(self.z0e, th)
        s11o, s21o = self._mode_s(self.z0o, th)
        return {
            "S11": (s11e + s11o) / 2,
            "S21": (s21e + s21o) / 2,
            "S31": (s21e - s21o) / 2,
            "S41": (s11e - s11o) / 2,
        }

    def directivity_db(self, f_hz: float) -> float:
        s = self.s(f_hz)
        p_c, p_i = abs(s["S41"]) ** 2, abs(s["S31"]) ** 2
        if p_i <= 0:
            return float("inf")
        if p_c <= 0:
            return float("-inf")
        return 10 * math.log10(p_c / p_i)

    def insertion_loss_db(self, f_hz: float) -> float:
        s = self.s(f_hz)
        return -10 * math.log10(max(abs(s["S21"]) ** 2, 1e-30))

    def coupling_db(self, f_hz: float) -> float:
        return -20 * math.log10(max(abs(self.s(f_hz)["S41"]), 1e-30))


def s_params(c: Coupler, f_hz: float) -> dict:
    return c.s(f_hz)
