"""Relay feedback test: limit cycle, Ku and Pu extraction.

Run: the relay (amplitude h about the design level y_sp, hysteresis eps)
drives the process until the oscillation is stationary, then measures

- Pu: the mean time between consecutive UPWARD crossings of y_sp
  (one period per crossing pair, averaged over the settled cycles),
- a:  half the peak-to-peak of the settled cycles
      (mean of local maxima minus mean of local minima, over 2),
- Ku = 4h / (pi * a)       (describing function of the ideal relay).

The hysteresis phase correction (asin(eps/a)) is applied by the ANALYTIC
comparison in process.analytic_ultimate; the raw describing-function Ku
is what the relay test itself yields.

Convergence guard: the test runs until the peak-to-peak drift over the
last 3 cycles is below amp_tol_frac of the mean AND at least min_cycles
completed, or max_time_s elapses (flagged as unconverged).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from .process import ProcessConfig, make_process, HysteresisRelay


@dataclass(frozen=True)
class RelayTestConfig:
    amplitude_percent: float = 3.0         # relay output amplitude h
    hysteresis_deg_c: float = 0.2          # eps, chattering guard
    y_sp_deg_c: float = 50.0               # bias level about which it cycles
    u_bias_percent: float | None = None    # heater bias; None -> y_sp / K
    min_cycles: int = 6
    amp_tol_frac: float = 0.02             # cycle-to-cycle drift tolerance
    max_time_s: float = 3000.0
    noise_sigma_deg_c: float = 0.0         # transmitter noise
    noise_seed: int = 9500

    def __post_init__(self):
        if self.amplitude_percent <= 0.0:
            raise ValueError("amplitude_percent must be positive")
        if self.hysteresis_deg_c < 0.0:
            raise ValueError("hysteresis_deg_c must be non-negative")
        if self.min_cycles < 3:
            raise ValueError("min_cycles must be >= 3")
        if self.amp_tol_frac <= 0.0:
            raise ValueError("amp_tol_frac must be positive")
        if self.max_time_s <= 0.0:
            raise ValueError("max_time_s must be positive")
        if self.noise_sigma_deg_c < 0.0:
            raise ValueError("noise_sigma_deg_c must be non-negative")


@dataclass
class RelayResult:
    ku: float
    pu_s: float
    amplitude_deg_c: float
    cycles_used: int
    converged: bool
    drift_frac: float
    t_s: np.ndarray
    y_deg_c: np.ndarray
    relay_out: np.ndarray


def _local_extrema(y: np.ndarray, y_sp: float):
    """Indices of local maxima above y_sp and minima below y_sp."""
    peaks, valleys = [], []
    for i in range(1, y.size - 1):
        if y[i] >= y[i - 1] and y[i] > y[i + 1] and y[i] > y_sp:
            peaks.append(i)
        elif y[i] <= y[i - 1] and y[i] < y[i + 1] and y[i] < y_sp:
            valleys.append(i)
    return np.asarray(peaks, dtype=int), np.asarray(valleys, dtype=int)


def run_relay_test(cfg: ProcessConfig, test_cfg: RelayTestConfig
                   ) -> RelayResult:
    """Drive the process with the hysteresis relay and extract (Ku, Pu)."""
    proc = make_process(cfg)
    # the relay test runs about the operating point: the bias is the
    # steady-state heater level that holds y_sp (u_bias = y_sp / K);
    # without it the symmetric +/-h output cannot even reach the band
    u_bias = test_cfg.u_bias_percent \
        if test_cfg.u_bias_percent is not None \
        else test_cfg.y_sp_deg_c / cfg.gain

    class BiasedRelay(HysteresisRelay):
        """Hysteresis relay on the bias level: u = u_bias +/- h."""

        def __init__(self):
            super().__init__(test_cfg.amplitude_percent,
                             test_cfg.hysteresis_deg_c,
                             test_cfg.y_sp_deg_c)
            self.u_bias = float(u_bias)

        def update(self, y):
            return self.u_bias + super().update(y)

    relay = BiasedRelay()
    dt = cfg.dt_s
    rng = np.random.default_rng(test_cfg.noise_seed)

    t_log, y_log, u_log = [], [], []
    up_crossings = []                       # times of upward y_sp crossings
    t = 0.0
    y_prev = proc.y
    converged = False
    pu = float("nan")
    amp = 0.0
    drift = float("inf")
    cycles = 0
    last_extract = -10**9
    n_step = 0

    while t < test_cfg.max_time_s:
        y_meas = proc.y + (rng.normal(0.0, test_cfg.noise_sigma_deg_c)
                           if test_cfg.noise_sigma_deg_c > 0.0 else 0.0)
        u = relay.update(y_meas)
        t_log.append(t)
        y_log.append(proc.y)                # TRUE process value is logged
        u_log.append(u)

        # upward crossing of y_sp on the TRUE signal (linear interpolation)
        if y_prev < test_cfg.y_sp_deg_c <= proc.y:
            frac = (test_cfg.y_sp_deg_c - y_prev) / (proc.y - y_prev) \
                if proc.y != y_prev else 0.0
            up_crossings.append(t - dt + frac * dt)
        y_prev = proc.y

        # extraction is O(n) over the log - run it at most every 500 steps
        # once enough crossings exist (the chattering-guard cases generate
        # thousands of crossings; per-step extraction would be O(n^2))
        if len(up_crossings) >= test_cfg.min_cycles + 2 and (
                n_step - last_extract >= 500 or len(up_crossings)
                == test_cfg.min_cycles + 2):
            last_extract = n_step
            y_arr = np.asarray(y_log)
            peaks, valleys = _local_extrema(y_arr, test_cfg.y_sp_deg_c)
            # keep only complete cycles inside the settled window
            n_use = test_cfg.min_cycles
            pks = peaks[-(n_use + 1):]
            vls = valleys[-(n_use + 1):]
            if pks.size >= 2 and vls.size >= 2:
                amp = float((np.mean(y_arr[pks]) - np.mean(y_arr[vls])) / 2.0)
                periods = np.diff(np.asarray(up_crossings[-(n_use + 1):]))
                pu = float(np.mean(periods))
                cycles = min(pks.size, vls.size)
                # drift over the last 3 cycles: peak-to-peak of the cycle
                # heights about the bias level
                heights = y_arr[pks] - test_cfg.y_sp_deg_c
                recent = heights[-3:]
                drift = float((recent.max() - recent.min())
                              / max(abs(amp), 1e-9))
                if len(up_crossings) - 1 >= test_cfg.min_cycles \
                        and drift <= test_cfg.amp_tol_frac:
                    converged = True
                    break
        proc.step(u)
        t += dt
        n_step += 1

    if not converged or amp <= 0.0 or not math.isfinite(pu):
        return RelayResult(ku=float("nan"), pu_s=float("nan"),
                           amplitude_deg_c=amp, cycles_used=cycles,
                           converged=False, drift_frac=drift,
                           t_s=np.asarray(t_log), y_deg_c=np.asarray(y_log),
                           relay_out=np.asarray(u_log))

    ku = 4.0 * test_cfg.amplitude_percent / (math.pi * amp)
    return RelayResult(ku=ku, pu_s=pu, amplitude_deg_c=amp,
                       cycles_used=cycles, converged=converged,
                       drift_frac=drift, t_s=np.asarray(t_log),
                       y_deg_c=np.asarray(y_log),
                       relay_out=np.asarray(u_log))
