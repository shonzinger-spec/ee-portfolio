"""Synthetic active anti-islanding response model and persistence relay."""
from __future__ import annotations
from collections.abc import Callable
from dataclasses import dataclass
import math
import numpy as np

CAUSES = {0: "none", 1: "passive_limit", 2: "active_response", 3: "measurement_lost"}


@dataclass(frozen=True)
class Config:
    sample_period_s: float = 0.01
    nominal_frequency_hz: float = 60.0
    dither_frequency_hz: float = 2.0
    frequency_shift_amplitude_hz: float = 0.04
    reactive_dither_pu: float = 0.02
    response_window_s: float = 1.0
    # RMS of the dither-shaped frequency response divided by the RMS of the frequency dither.
    response_ratio_trip: float = 0.5
    # Share of the detrended frequency variation that the dither must explain.
    response_coherence_trip: float = 0.6
    minimum_frequency_dither_rms_hz: float = 0.005
    minimum_reactive_dither_rms_pu: float = 0.0025
    response_persistence_s: float = 0.20
    passive_frequency_limit_hz: float = 0.5
    passive_voltage_min_pu: float = 0.88
    passive_voltage_max_pu: float = 1.10
    passive_persistence_s: float = 0.10
    missing_persistence_s: float = 0.10
    plant_time_constant_s: float = 0.08

    def validate(self):
        if not all(math.isfinite(x) and x > 0 for x in self.__dict__.values()):
            raise ValueError("relay settings must be positive and finite")
        if self.passive_voltage_min_pu >= self.passive_voltage_max_pu:
            raise ValueError("invalid voltage window")
        if self.dither_frequency_hz >= 0.5 / self.sample_period_s:
            raise ValueError("dither must be below Nyquist frequency")
        if self.response_coherence_trip >= 1:
            raise ValueError("coherence threshold must be below one")
        if self.response_window_s * self.dither_frequency_hz < 2 - 1e-9:
            raise ValueError("response window must span at least two dither cycles")


def simulate_case(island: bool, duration_s: float = 4.0, config: Config = Config(), seed: int = 1,
                  frequency_noise_hz: float = .005, voltage_noise_pu: float = .001, *,
                  separation_s: float = 0.0, response_scale: float = 1.0,
                  grid_disturbance_hz: Callable[[np.ndarray], np.ndarray] | None = None):
    """Relay inputs for a grid-connected system that, if `island`, separates at `separation_s`.

    `response_scale` weakens the island's response. `grid_disturbance_hz` adds a grid frequency
    change as a function of time.
    """
    config.validate()
    if not all(math.isfinite(x) and x >= 0 for x in (frequency_noise_hz, voltage_noise_pu, separation_s, response_scale)):
        raise ValueError("noise, separation and response settings must be finite and nonnegative")
    if not (math.isfinite(duration_s) and duration_s > 0) or (island and separation_s >= duration_s):
        raise ValueError("duration must be positive and extend past the separation")
    n = int(round(duration_s / config.sample_period_s))
    t = np.arange(n) * config.sample_period_s
    phase = 2 * np.pi * config.dither_frequency_hz * t
    f_dither = config.frequency_shift_amplitude_hz * np.sin(phase)
    q_dither = config.reactive_dither_pu * np.cos(phase)
    separated = island & (t >= separation_s - 1e-9)
    # Reduced-order grid stiffness contrast: a connected grid suppresses the dither response;
    # a matched local RLC island follows the active-frequency and reactive-power perturbations.
    gain_f = np.where(separated, 1.35 * response_scale, .025)
    gain_q = np.where(separated, 1.8 * response_scale, .04)
    target = gain_f * f_dither + gain_q * q_dither
    response = np.zeros(n)
    alpha = config.sample_period_s / (config.plant_time_constant_s + config.sample_period_s)
    rng = np.random.default_rng(seed)
    for k in range(1, n):
        response[k] = response[k - 1] + alpha * (target[k] - response[k - 1])
    frequency = config.nominal_frequency_hz + response + rng.normal(0, frequency_noise_hz, n)
    if grid_disturbance_hz is not None:
        frequency = frequency + grid_disturbance_hz(t)
    # The matched load keeps passive voltage/frequency shifts inside normal thresholds.
    voltage = 1.0 + np.where(separated, 0.015, 0.01) * q_dither + rng.normal(0, voltage_noise_pu, n)
    return {"time_s": t, "frequency_hz": frequency, "voltage_pu": voltage,
            "frequency_dither_hz": f_dither, "reactive_dither_pu": q_dither, "true_island": separated}


def _dither_response(deviation, fd, qd):
    """Response ratio and coherence of frequency with the two dithers, ignoring offset and drift."""
    use = np.isfinite(deviation)
    if np.count_nonzero(use) < 0.8 * len(use):
        return 0.0, 0.0
    ramp = np.linspace(-1, 1, len(use))[use]
    drift, _ = np.linalg.qr(np.column_stack((np.ones(len(ramp)), ramp)))
    dither = np.column_stack((fd[use], qd[use]))
    x = dither - drift @ (drift.T @ dither)
    y = deviation[use] - drift @ (drift.T @ deviation[use])
    beta = np.linalg.lstsq(x, y, rcond=None)[0]
    fitted = x @ beta
    ratio = np.std(np.column_stack((fd, qd)) @ beta) / np.std(fd)
    return float(ratio), float(fitted @ fitted / max(y @ y, 1e-30))


def detect_islanding(signals, config: Config = Config()):
    """Run the relay. A missing frequency or voltage reading is passed as NaN."""
    config.validate()
    t, freq, volt, fd, qd = (np.asarray(signals[key], float) for key in (
        "time_s", "frequency_hz", "voltage_pu", "frequency_dither_hz", "reactive_dither_pu"))
    if not (t.ndim == 1 and len(t) > 0 and all(a.shape == t.shape for a in (freq, volt, fd, qd))):
        raise ValueError("relay signal vectors must have matching nonzero shapes")
    if not all(np.isfinite(a).all() for a in (t, fd, qd)):
        raise ValueError("time and the relay's own dither must be finite")

    def samples(seconds):
        return max(1, int(round(seconds / config.sample_period_s)))
    w = samples(config.response_window_s)
    ratio = np.zeros(len(t)); coherence = np.zeros(len(t))
    trip = np.zeros(len(t), dtype=bool); cause = np.zeros(len(t), dtype=np.int8)
    active_available = np.zeros(len(t), dtype=bool)
    active_count = passive_count = missing_count = latched = 0
    for k in range(len(t)):
        if k + 1 >= w:
            sl = slice(k + 1 - w, k + 1)
            active_available[k] = (np.std(fd[sl]) >= config.minimum_frequency_dither_rms_hz
                                   and np.std(qd[sl]) >= config.minimum_reactive_dither_rms_pu)
            if active_available[k]:
                ratio[k], coherence[k] = _dither_response(freq[sl] - config.nominal_frequency_hz, fd[sl], qd[sl])
        missing = not (np.isfinite(freq[k]) and np.isfinite(volt[k]))
        missing_count = missing_count + 1 if missing else 0
        passive_bad = (abs(freq[k] - config.nominal_frequency_hz) > config.passive_frequency_limit_hz or
                       volt[k] < config.passive_voltage_min_pu or volt[k] > config.passive_voltage_max_pu)
        if passive_bad:
            passive_count += 1
        elif not missing:  # a missing reading neither supports nor clears a passive pickup
            passive_count = 0
        active = ratio[k] > config.response_ratio_trip and coherence[k] >= config.response_coherence_trip
        active_count = active_count + 1 if active else 0
        if not latched:
            if passive_count >= samples(config.passive_persistence_s):
                latched = 1
            elif active_count >= samples(config.response_persistence_s):
                latched = 2
            elif missing_count >= samples(config.missing_persistence_s):
                latched = 3
        trip[k], cause[k] = bool(latched), latched
    ix = np.flatnonzero(trip)
    return {"response_ratio": ratio, "response_coherence": coherence, "trip": trip, "trip_cause": cause,
            "active_detection_available": active_available,
            "trip_time_s": float(t[ix[0]]) if len(ix) else None}
