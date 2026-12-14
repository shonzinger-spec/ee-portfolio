"""Positional PID with anti-windup and derivative filtering.

    u = Kp*(e + (1/Ti)*integral(e) - Td*d(ȳ)/dt) + u_bias

- derivative acts on the filtered MEASUREMENT (derivative kick avoided),
  first-order filtered with tau_d = Td/10;
- conditional anti-windup: the integral freezes while the output is
  saturated and the error would push it deeper;
- output clamped to [0, 100] % heater span.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from .process import ProcessConfig


@dataclass(frozen=True)
class PIDConfig:
    kp: float
    ti_s: float
    td_s: float
    u_min_percent: float = 0.0
    u_max_percent: float = 100.0
    dt_s: float = 0.1

    def __post_init__(self):
        if self.kp <= 0.0:
            raise ValueError("kp must be positive")
        if self.ti_s <= 0.0:
            raise ValueError("ti_s must be positive")
        if self.td_s < 0.0:
            raise ValueError("td_s must be non-negative")
        if self.u_min_percent >= self.u_max_percent:
            raise ValueError("u_min must be below u_max")
        if self.dt_s <= 0.0:
            raise ValueError("dt_s must be positive")


class PIDController:
    def __init__(self, cfg: PIDConfig, y_sp: float, u_bias: float):
        if not 0.0 <= u_bias <= 100.0:
            raise ValueError("u_bias must be within the output span")
        self.cfg = cfg
        self.y_sp = float(y_sp)
        self.u_bias = float(u_bias)
        self.integral = 0.0
        self.y_filt = None
        self.d_filt = 0.0
        self.u_last = u_bias

    def _tau_d(self) -> float:
        return max(self.cfg.td_s / 10.0, self.cfg.dt_s)

    def step(self, y_meas: float) -> float:
        cfg = self.cfg
        e = self.y_sp - y_meas

        # derivative on filtered measurement
        tau_d = self._tau_d()
        alpha = cfg.dt_s / (tau_d + cfg.dt_s)
        y_raw = y_meas
        if self.y_filt is None:
            self.y_filt = y_raw
        self.d_filt = (1.0 - alpha) * self.d_filt \
            + alpha * (y_raw - self.y_filt) / cfg.dt_s
        self.y_filt = y_raw

        unsat = cfg.kp * e + self.integral - cfg.kp * cfg.td_s * self.d_filt \
            + self.u_bias
        u = max(cfg.u_min_percent, min(cfg.u_max_percent, unsat))
        saturated = abs(unsat - u) > 1e-12
        pushes_deeper = saturated and (e * (1.0 if unsat > u else -1.0) > 0.0)
        if not pushes_deeper:
            self.integral += cfg.kp * e * cfg.dt_s / cfg.ti_s
            # keep the integral within what the actuator can absorb
            lo = cfg.u_min_percent - self.u_bias
            hi = cfg.u_max_percent - self.u_bias
            self.integral = max(lo, min(hi, self.integral))
        self.u_last = u
        return u
