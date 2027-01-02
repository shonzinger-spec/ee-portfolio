"""Reflection per frequency from the voltage and current at one point of a transmission line.

The signal must repeat. Its last full period is split into its harmonics, so each frequency gets one exact answer
and no time window has to be chosen.
"""

from __future__ import annotations

from dataclasses import dataclass
import math

import numpy as np


@dataclass(frozen=True)
class Waveform:
    time_s: np.ndarray
    voltage_v: np.ndarray
    current_a: np.ndarray  # positive into the load

    def __post_init__(self) -> None:
        for name in ("time_s", "voltage_v", "current_a"):
            object.__setattr__(self, name, np.asarray(getattr(self, name), dtype=float))
        t, v, i = self.time_s, self.voltage_v, self.current_a
        if t.ndim != 1 or not t.shape == v.shape == i.shape or len(t) < 16:
            raise ValueError("time, voltage and current must be equally long lists of at least 16 samples")
        if not (np.isfinite(t).all() and np.isfinite(v).all() and np.isfinite(i).all()):
            raise ValueError("samples must be finite")
        if np.any(np.diff(t) <= 0):
            raise ValueError("time must increase from sample to sample")


def _positive(**values: float) -> None:
    for name, value in values.items():
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
            raise ValueError(f"{name} must be a positive number")


def port_waves(w: Waveform, z0_ohm: float) -> tuple[np.ndarray, np.ndarray]:
    """Voltage of the wave going to the load and of the wave coming back."""
    return (w.voltage_v + z0_ohm * w.current_a) / 2, (w.voltage_v - z0_ohm * w.current_a) / 2


def one_period(t: np.ndarray, x: np.ndarray, end_s: float, period_s: float, samples: int) -> np.ndarray:
    """The period that ends at end_s, at evenly spaced times."""
    return np.interp(end_s - period_s + period_s * np.arange(samples) / samples, t, x)


def analyze(w: Waveform, period_s: float, z0_ohm: float = 50.0, vswr_limit: float = 2.0, min_incident: float = 0.01, settled: float = 0.01) -> dict:
    """Harmonics whose incident part is below min_incident times the strongest one are left out: nothing there to compare with."""
    _positive(period_s=period_s, z0_ohm=z0_ohm, min_incident=min_incident, settled=settled)
    if isinstance(vswr_limit, bool) or not math.isfinite(vswr_limit) or vswr_limit <= 1:
        raise ValueError("vswr_limit must be above 1")
    t, end = w.time_s, w.time_s[-1]
    if end - t[0] < 2 * period_s * (1 - 1e-9):
        raise ValueError("the record must hold at least two periods")
    a, b = port_waves(w, z0_ohm)
    if np.count_nonzero(t > end - period_s) < 32:
        raise ValueError("too few samples in a period")
    samples = 2 * max(32, math.ceil(period_s / float(np.median(np.diff(t)))))
    last = [one_period(t, x, end, period_s, samples) for x in (a, b)]
    before = [one_period(t, x, end - period_s, period_s, samples) for x in (a, b)]
    swing = float(np.ptp(last[0]))
    if swing <= 0:
        raise ValueError("no changing incident signal in the last period")
    drift = max(float(np.sqrt(np.mean((x - y) ** 2))) for x, y in zip(last, before)) / swing
    if drift > settled:
        raise ValueError(f"the last two periods differ by {100 * drift:.1f} % of the signal: simulate for longer, or check the period")
    fa, fb = (2 * np.fft.rfft(x)[1:samples // 4] / samples for x in last)  # amplitudes; the top half of the spectrum is not reliable
    strong = np.abs(fa) >= min_incident * np.abs(fa).max()
    f = np.round(np.arange(1, samples // 4)[strong] / period_s, 3)
    gamma = fb[strong] / fa[strong]
    size = np.abs(gamma)
    with np.errstate(divide="ignore", invalid="ignore"):
        vswr = np.where(size < 1, (1 + size) / np.where(size < 1, 1 - size, 1), np.inf)
        load = z0_ohm * (1 + gamma) / (1 - gamma)
    over = vswr > vswr_limit
    returned = float(np.sum(np.abs(fb) ** 2) / np.sum(np.abs(fa) ** 2))
    first = int(np.argmax(over)) if over.any() else len(f)
    return {"time_s": t, "incident_v": a, "reflected_v": b, "frequency_hz": f, "incident_amplitude_v": np.abs(fa[strong]), "gamma": gamma, "vswr": vswr,
            "load_ohm": load, "over_limit": over, "first_over_limit_hz": float(f[first]) if first < len(f) else None,
            "last_within_limit_hz": float(f[first - 1]) if first else None,
            "returned_power_share": returned, "largest_reflected_share": float(np.abs(b - b[0]).max() / np.ptp(a)), "arrival_s": arrival(t, a),
            "change_between_periods": drift, "more_back_than_sent": returned > 1.001, "period_s": period_s, "z0_ohm": z0_ohm, "vswr_limit": vswr_limit}


def arrival(t: np.ndarray, incident: np.ndarray, share: float = 0.05) -> float:
    """First moment the incident wave has moved by 5 % of its full swing."""
    return float(t[int(np.argmax(np.abs(incident - incident[0]) >= share * np.ptp(incident)))])
