"""Processes: FOPDT/SOPDT heating plants simulated in discrete time.

FOPDT (first-order plus dead time) is the canonical heating-process model:

    G(s) = K * exp(-theta*s) / (tau*s + 1)

Simulated exactly at a fixed sample time: the lag via its exact ZOH
difference equation (y[k] = a*y[k-1] + (1-a)*K*u[k-d]), the dead time via
a ring buffer of d samples, where a = exp(-dt/tau) and d = round(theta/dt).

The relay test identifies the ultimate point (Ku, Pu).  For FOPDT the
analytic point is exact and is what the checks compare against: with
hysteresis half-width eps, the limit cycle settles where the process
phase lag plus the hysteresis phase reach -180 degrees,

    atan(w*tau) + w*theta + asin(eps/a) = pi,      Ku = sqrt(1+(w*tau)^2)/K

with a the oscillation amplitude; eps -> 0 recovers the classic
atan(w*tau) + w*theta = pi.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from scipy import optimize


@dataclass(frozen=True)
class ProcessConfig:
    gain: float = 5.0                      # K, degC per % heater
    time_constant_s: float = 120.0         # tau
    dead_time_s: float = 15.0              # theta
    second_pole_s: float | None = None     # None = FOPDT; else SOPDT tau2
    dt_s: float = 0.1                      # simulation sample time
    y_init: float = 50.0                   # initial process value, degC

    def __post_init__(self):
        if self.gain <= 0.0:
            raise ValueError("gain must be positive")
        if self.time_constant_s <= 0.0:
            raise ValueError("time_constant_s must be positive")
        if self.dead_time_s < 0.0:
            raise ValueError("dead_time_s must be non-negative")
        if self.second_pole_s is not None and self.second_pole_s <= 0.0:
            raise ValueError("second_pole_s must be positive when set")
        if self.dt_s <= 0.0:
            raise ValueError("dt_s must be positive")

    @property
    def dead_samples(self) -> int:
        return int(round(self.dead_time_s / self.dt_s))


class FOPDTProcess:
    """Exact discrete FOPDT with a delay ring buffer."""

    def __init__(self, cfg: ProcessConfig):
        self.cfg = cfg
        self.a = math.exp(-cfg.dt_s / cfg.time_constant_s)
        self.buf = np.full(max(1, cfg.dead_samples), cfg.y_init / cfg.gain)
        self.y = float(cfg.y_init)

    def step(self, u_percent: float) -> float:
        u_delayed = float(self.buf[0])
        self.buf[:-1] = self.buf[1:]
        if self.buf.size:
            self.buf[-1] = u_percent
        self.y = self.a * self.y + (1.0 - self.a) * self.cfg.gain * u_delayed
        return self.y


class SOPDTProcess:
    """Second-order + dead time: a second lag cascaded on the FOPDT core."""

    def __init__(self, cfg: ProcessConfig):
        if cfg.second_pole_s is None:
            raise ValueError("SOPDTProcess needs second_pole_s")
        self.cfg = cfg
        self.a1 = math.exp(-cfg.dt_s / cfg.time_constant_s)
        self.a2 = math.exp(-cfg.dt_s / cfg.second_pole_s)
        self.x = cfg.y_init / cfg.gain      # first-lag state
        self.buf = np.full(max(1, cfg.dead_samples), cfg.y_init / cfg.gain)
        self.y = float(cfg.y_init)

    def step(self, u_percent: float) -> float:
        u_delayed = float(self.buf[0])
        self.buf[:-1] = self.buf[1:]
        if self.buf.size:
            self.buf[-1] = u_percent
        self.x = self.a1 * self.x + (1.0 - self.a1) * u_delayed
        self.y = self.a2 * self.y + (1.0 - self.a2) * self.cfg.gain * self.x
        return self.y


def make_process(cfg: ProcessConfig):
    """FOPDT or SOPDT depending on the config."""
    if cfg.second_pole_s is None:
        return FOPDTProcess(cfg)
    return SOPDTProcess(cfg)


def analytic_ultimate(gain: float, tau_s: float, theta_s: float,
                      eps_over_a: float = 0.0):
    """Analytic (Ku, Pu) of a FOPDT process at the relay/hysteresis point.

    Solves atan(w*tau) + w*theta + asin(eps_over_a) = pi for w, then
    Ku = sqrt(1 + (w*tau)^2) / gain and Pu = 2*pi/w.  eps_over_a is the
    hysteresis half-width over the oscillation amplitude (0 = ideal
    relay, the classic -180 deg crossing)."""
    phi_h = math.asin(min(1.0, max(-1.0, eps_over_a)))

    def phase_lag(w):
        return math.atan(w * tau_s) + w * theta_s + phi_h - math.pi

    w = float(optimize.brentq(phase_lag, 1e-6, 1e3))
    ku = math.sqrt(1.0 + (w * tau_s) ** 2) / gain
    return ku, 2.0 * math.pi / w


class HysteresisRelay:
    """Symmetric relay with hysteresis: +h above y_sp+eps, -h below
    y_sp-eps, holds the previous state inside the band (the standard
    chattering guard for noisy transmitters)."""

    def __init__(self, amplitude: float, hysteresis: float, y_sp: float):
        if amplitude <= 0.0:
            raise ValueError("relay amplitude must be positive")
        if hysteresis < 0.0:
            raise ValueError("hysteresis must be non-negative")
        self.h = float(amplitude)
        self.eps = float(hysteresis)
        self.y_sp = float(y_sp)
        self.state = self.h

    def update(self, y: float) -> float:
        if y > self.y_sp + self.eps:
            self.state = -self.h
        elif y < self.y_sp - self.eps:
            self.state = self.h
        return self.state
