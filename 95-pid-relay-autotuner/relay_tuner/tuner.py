"""Tuning rules and closed-loop step-test metrics.

Rules from the identified ultimate pair (Ku, Pu):

- Ziegler-Nichols closed-loop:  Kp = 0.6*Ku, Ti = 0.5*Pu, Td = 0.125*Pu
  (quarter-amplitude decay by design - aggressive, ~25 % first overshoot);
- Tyreus-Luyben:                Kp = Ku/2.2,  Ti = 2.2*Pu, Td = Pu/6.3
  (the gentler rule: roughly half the gain, double the integral time).

The step test drives the SAME discrete process with the tuned PID from
y0 to y_sp and reports overshoot, decay ratio (second peak / first peak),
and 2 % settling time.  These are the checks the README quotes.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from .pid import PIDConfig, PIDController
from .process import ProcessConfig, make_process


@dataclass(frozen=True)
class TuningResult:
    rule: str
    kp: float
    ti_s: float
    td_s: float


def tuning_rules(ku: float, pu_s: float) -> tuple:
    """(ZN, TL) PID terms from the relay-identified (Ku, Pu)."""
    zn = TuningResult("ziegler-nichols", 0.6 * ku, 0.5 * pu_s, 0.125 * pu_s)
    tl = TuningResult("tyreus-luyben", ku / 2.2, 2.2 * pu_s, pu_s / 6.3)
    return zn, tl


@dataclass
class StepMetrics:
    overshoot_percent: float
    decay_ratio: float
    settling_s: float                      # 2 % band
    rise_s: float                          # 10-90 %
    steady_state_err: float
    t_s: np.ndarray
    y_deg_c: np.ndarray
    u_percent: np.ndarray


def closed_loop_step_test(cfg: ProcessConfig, pid_cfg: PIDConfig,
                          y0: float = 50.0, y_sp: float = 60.0,
                          duration_s: float = 1500.0,
                          u_bias: float | None = None) -> StepMetrics:
    """Tuned-PID closed-loop step response on the same discrete process."""
    proc = make_process(cfg)
    # bias: the heater level that holds y0 in steady state (u = y/K)
    if u_bias is None:
        u_bias = y0 / cfg.gain
    proc.y = y0
    if hasattr(proc, "x"):
        proc.x = y0 / cfg.gain
    proc.buf[:] = u_bias
    pid = PIDController(pid_cfg, y_sp, u_bias)

    dt = cfg.dt_s
    n = int(duration_s / dt)
    t = np.arange(n) * dt
    y = np.empty(n)
    u = np.empty(n)
    for k in range(n):
        y[k] = proc.y
        u[k] = pid.step(proc.y)
        proc.step(u[k])

    # metrics on the true response
    span = y_sp - y0
    peak = float(np.max(y))
    overshoot = max(0.0, (peak - y_sp) / span * 100.0)
    # peaks above the setpoint for the decay ratio
    above = y > y_sp
    peaks = []
    for i in range(1, n - 1):
        if above[i] and above[i] and y[i] >= y[i - 1] and y[i] >= y[i + 1]:
            if peaks and i - peaks[-1] < int(0.3 * cfg.time_constant_s / dt):
                continue
            peaks.append(i)
    if len(peaks) >= 2:
        p1, p2 = y[peaks[0]], y[peaks[1]]
        decay = max(0.0, (p1 - y_sp)) and max(0.0, (p2 - y_sp)) / (p1 - y_sp)
    else:
        decay = 0.0
    # 2 % settling: last time |y - y_sp| > 0.02*span
    band = 0.02 * abs(span)
    out_idx = np.where(np.abs(y - y_sp) > band)[0]
    settling = float(t[out_idx[-1]]) if out_idx.size else 0.0
    # 10-90 % rise
    i10 = np.argmax(y >= y0 + 0.1 * span)
    i90 = np.argmax(y >= y0 + 0.9 * span)
    rise = float(t[i90] - t[i10]) if y[i90] >= y0 + 0.9 * span else float("nan")
    return StepMetrics(overshoot_percent=overshoot, decay_ratio=float(decay),
                       settling_s=settling, rise_s=rise,
                       steady_state_err=float(y[-1] - y_sp),
                       t_s=t, y_deg_c=y, u_percent=u)
