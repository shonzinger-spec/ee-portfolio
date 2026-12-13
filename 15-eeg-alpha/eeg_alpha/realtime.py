"""Real-time envelope tracking and the alert state machine.

Rolling RMS envelope (equation 16). After the causal 8-12 Hz band-pass, the
engine keeps the most recent M = round(rms_window_s x fs) filtered samples per
channel in a ring buffer and emits, once per rms_hop_s, the root-mean-square

    RMS_c[k] = sqrt( (1/M) sum_{i=0}^{M-1} y_c^2[k - i] )                       (16)

the short-time power of the alpha band in uV (its square is mean-square power in
uV^2, alpha_power_uv2). The window must be long enough to span several alpha
cycles (0.5 s ~ 5 cycles at 10 Hz) yet short enough to follow the Berger
transitions; the hop sets the update cadence of everything downstream.

Latency budget (equation 17). Nothing can alert faster than the physics of the
chain allows. The first hop at which a state change can possibly be reported is

    t_first = 3 x tau_g + rms_window_s + engage_dwell_s (+ one hop)             (17)

with tau_g the band-pass group delay at the alpha centre (equation 14): the
filter must first carry the new state through, and a narrow-band IIR needs
~3 time constants to BUILD the new oscillation before any RMS window can see
it; then a full RMS window (the oldest samples in the ring still carry the old
state), then the engage dwell (dwell logic below). The S05 check pins the
measured onset lag to this budget.

Alert state machine (equations 18-19). A two-threshold Schmitt trigger with
per-state dwell times, running one step per RMS hop on the scored envelope:

    engage: alert OFF -> ON  after ENGAGE_DWELL_S of
            envelope > thr_on            (thr_on = threshold_uv)              (18)
    release: alert ON -> OFF after RELEASE_DWELL_S of
            envelope < thr_off           (thr_off = thr_on x (1 - hysteresis)) (19)

The hysteresis gap keeps a hovering envelope from toggling the alert at the
threshold itself; the dwell times require the crossing to persist. An unscored
hop (quality gate withheld, settle period) resets both dwell counters and forces
the alert OFF - the engine never asserts relaxation across a gap it could not
observe. Every engage/release transition is counted for the flicker check.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class RmsConfig:
    """Rolling-RMS envelope settings (equations 16-17); validated on construction."""

    rms_window_s: float = 0.5
    rms_hop_s: float = 0.125
    tau_filter_s: float = 0.0        # band-pass group delay at the alpha centre

    def __post_init__(self):
        if not 0.02 <= self.rms_window_s <= 5.0:
            raise ValueError("rms_window_s outside 0.02-5.0 s")
        if not 0.004 <= self.rms_hop_s <= 1.0:
            raise ValueError("rms_hop_s outside 0.004-1.0 s")
        if self.rms_hop_s > self.rms_window_s:
            raise ValueError("rms_hop_s must not exceed rms_window_s")
        if self.tau_filter_s < 0.0:
            raise ValueError("tau_filter_s must be >= 0")

    def window_samples(self, fs_hz: float) -> int:
        """Ring length of equation (16) at the given sample rate."""
        if fs_hz <= 0.0:
            raise ValueError("sample rate must be positive")
        return max(int(round(self.rms_window_s * fs_hz)), 4)

    def latency_budget_s(self, engage_dwell_s: float) -> float:
        """Equation (17): earliest possible alert after a state change (filter
        ring-up 3 x tau_g + full RMS window + engage dwell)."""
        if engage_dwell_s < 0.0:
            raise ValueError("engage dwell must be >= 0")
        return 3.0 * self.tau_filter_s + self.rms_window_s + engage_dwell_s


class RollingRms:
    """Per-channel ring buffer of filtered samples feeding equation (16).

    push(block) appends a (n_samples, n_channels) block; value() returns the
    per-channel RMS over the most recent window_samples entries (all pushed
    samples if fewer). Keeps one float64 ring of (window_samples, n_channels).
    """

    def __init__(self, n_channels: int, window_samples: int):
        if n_channels < 1 or window_samples < 1:
            raise ValueError("need at least one channel and one sample")
        self._ring = np.zeros((window_samples, n_channels))
        self._window = window_samples
        self._filled = 0
        self._next = 0

    def push(self, block: np.ndarray) -> None:
        block = np.asarray(block, dtype=float)
        if block.ndim != 2 or block.shape[1] != self._ring.shape[1]:
            raise ValueError("block must be (n_samples, n_channels)")
        n = block.shape[0]
        if n >= self._window:
            self._ring[:] = block[-self._window:]
            self._filled = self._window
            self._next = 0
            return
        end = self._next + n
        if end <= self._window:
            self._ring[self._next:end] = block
        else:
            first = self._window - self._next
            self._ring[self._next:] = block[:first]
            self._ring[:end - self._window] = block[first:]
        self._next = end % self._window
        self._filled = min(self._filled + n, self._window)

    @property
    def filled_samples(self) -> int:
        return self._filled

    @property
    def window_size(self) -> int:
        """Ring length in samples (the equation (16) window)."""
        return self._window

    def value(self) -> np.ndarray:
        """Equation (16) per channel over the valid ring contents."""
        valid = self._ring if self._filled == self._window else self._ring[:self._filled]
        if valid.shape[0] == 0:
            return np.zeros(self._ring.shape[1])
        return np.sqrt(np.mean(valid ** 2, axis=0))


class AlertStateMachine:
    """Equations (18)-(19): dwell + hysteresis alert logic, one update per hop.

    update(env, thr_on, thr_off, scored) advances the machine one hop. Alert
    engages after engage_hops consecutive scored hops with env > thr_on and
    releases after release_hops consecutive scored hops with env < thr_off; any
    unscored hop resets both counters and clears the alert. switch_count and
    engage_times (hop indices) feed the flicker and latency checks.
    """

    def __init__(self, engage_dwell_s: float, release_dwell_s: float, hop_s: float):
        if engage_dwell_s < 0.0 or release_dwell_s < 0.0:
            raise ValueError("dwell times must be >= 0")
        if hop_s <= 0.0:
            raise ValueError("hop must be positive")
        self._engage_hops = int(round(engage_dwell_s / hop_s))
        self._release_hops = int(round(release_dwell_s / hop_s))
        self._hop_s = hop_s
        self.alert = False
        self._above = 0
        self._below = 0
        self.switch_count = 0
        self.engage_times_s: list[float] = []
        self.release_times_s: list[float] = []
        self._hop_index = 0

    def update(self, env_uv: float, thr_on_uv: float, thr_off_uv: float,
               scored: bool) -> bool:
        if thr_off_uv > thr_on_uv:
            raise ValueError("thr_off must not exceed thr_on (hysteresis inverted)")
        if not scored:
            self._above = 0
            self._below = 0
            if self.alert:
                self.alert = False
                self.switch_count += 1
                self.release_times_s.append(self._hop_index * self._hop_s)
            self._hop_index += 1
            return self.alert
        if not self.alert:
            self._above = self._above + 1 if env_uv > thr_on_uv else 0
            if self._above >= self._engage_hops:
                self.alert = True
                self._below = 0
                self.switch_count += 1
                self.engage_times_s.append(self._hop_index * self._hop_s)
        else:
            self._below = self._below + 1 if env_uv < thr_off_uv else 0
            if self._below >= self._release_hops:
                self.alert = False
                self._above = 0
                self.switch_count += 1
                self.release_times_s.append(self._hop_index * self._hop_s)
        self._hop_index += 1
        return self.alert
