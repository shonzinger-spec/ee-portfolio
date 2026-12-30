"""Synthetic waveform generation and one-cycle mho distance relay logic."""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
from typing import Any

import numpy as np


@dataclass(frozen=True)
class Zone:
    number: int
    reach_ohms: complex
    delay_s: float

    def __post_init__(self) -> None:
        if self.number not in (1, 2, 3):
            raise ValueError("zone number must be 1, 2, or 3")
        if not np.isfinite([self.reach_ohms.real, self.reach_ohms.imag, self.delay_s]).all():
            raise ValueError("zone settings must be finite")
        if abs(self.reach_ohms) <= 0 or self.delay_s < 0:
            raise ValueError("zone reach must be nonzero and delay nonnegative")
        if self.reach_ohms.real < 0 or self.reach_ohms.imag <= 0:
            raise ValueError("zone reach must be forward: nonnegative resistance and positive reactance")


@dataclass(frozen=True)
class RelayConfig:
    frequency_hz: float
    sample_rate_hz: float
    line_impedance_ohm: complex
    zones: tuple[Zone, ...]
    # Below this RMS current the ratio V/I is mostly noise, so no zone may operate.
    min_current_a_rms: float = 50.0
    # A window whose samples miss its own fitted sinusoid by more than this fraction still
    # spans a change. Its phasor is not used until the change has left the window.
    max_window_misfit: float = 0.05

    def __post_init__(self) -> None:
        if not np.isfinite([self.frequency_hz, self.sample_rate_hz]).all():
            raise ValueError("frequency and sample rate must be finite")
        if self.frequency_hz <= 0 or self.sample_rate_hz <= 0:
            raise ValueError("frequency and sample rate must be positive")
        samples_per_cycle = self.sample_rate_hz / self.frequency_hz
        if not np.isclose(samples_per_cycle, round(samples_per_cycle), atol=1e-9):
            raise ValueError("sample rate must provide an integer number of samples per cycle")
        if samples_per_cycle < 8:
            raise ValueError("at least eight samples per cycle are required")
        if len(self.zones) != 3 or tuple(z.number for z in self.zones) != (1, 2, 3):
            raise ValueError("configure exactly zones 1, 2, and 3 in order")
        reaches = [abs(zone.reach_ohms) for zone in self.zones]
        if not (reaches[0] < reaches[1] < reaches[2]):
            raise ValueError("zone reaches must increase from zone 1 to zone 3")
        delays = [zone.delay_s for zone in self.zones]
        if not delays[0] <= delays[1] <= delays[2]:
            raise ValueError("zone delays must not decrease from zone 1 to zone 3")
        if not (np.isfinite(self.min_current_a_rms) and self.min_current_a_rms > 0):
            raise ValueError("minimum current must be positive")
        if not 0 < self.max_window_misfit < 1:
            raise ValueError("window misfit limit must be between 0 and 1")
        if not np.isfinite([self.line_impedance_ohm.real, self.line_impedance_ohm.imag]).all():
            raise ValueError("line impedance must be finite")

    @property
    def samples_per_cycle(self) -> int:
        return int(round(self.sample_rate_hz / self.frequency_hz))


@dataclass(frozen=True)
class Scenario:
    name: str
    duration_s: float
    fault_time_s: float
    fault_fraction: float | None
    fault_resistance_ohm: float
    fault_current_a_rms: float
    prefault_voltage_v_rms: float
    prefault_current_a_rms: float
    config: RelayConfig

    def __post_init__(self) -> None:
        vals = [self.duration_s, self.fault_time_s, self.fault_resistance_ohm,
                self.fault_current_a_rms, self.prefault_voltage_v_rms,
                self.prefault_current_a_rms]
        if not np.isfinite(vals).all():
            raise ValueError("scenario values must be finite")
        if self.duration_s <= 1 / self.config.frequency_hz:
            raise ValueError("duration must exceed one cycle")
        if not 0 < self.fault_time_s < self.duration_s:
            raise ValueError("fault time must lie inside the simulated record")
        if self.fault_fraction is not None and not 0 <= self.fault_fraction <= 3:
            raise ValueError("fault fraction must be between 0 and 3 line lengths")
        if self.fault_resistance_ohm < 0:
            raise ValueError("fault resistance must be nonnegative")
        if self.fault_current_a_rms <= 0 or self.prefault_current_a_rms <= 0:
            raise ValueError("currents must be positive")
        if self.prefault_voltage_v_rms <= 0:
            raise ValueError("prefault voltage must be positive")


def mho_contains(z: complex, reach: complex, *, tolerance: float = 1e-10) -> bool:
    """Return whether impedance lies in a forward mho circle through the origin."""
    if abs(reach) == 0:
        raise ValueError("mho reach cannot be zero")
    center = reach / 2
    radius = abs(reach) / 2
    return abs(z - center) <= radius + tolerance * max(1.0, radius)


def sliding_phasors(samples: np.ndarray, config: RelayConfig) -> tuple[np.ndarray, np.ndarray]:
    """Compute one-cycle RMS Fourier phasors, aligned to each window's end time.

    The first `N-1` samples have no full-cycle estimate and are returned as NaN.
    For rows shaped `(sample, phase)`, the result has the same shape.
    """
    values = np.asarray(samples, dtype=float)
    if values.ndim == 1:
        values = values[:, None]
    if values.ndim != 2 or values.shape[0] == 0 or not np.isfinite(values).all():
        raise ValueError("samples must be a nonempty finite 1D or 2D array")
    n = config.samples_per_cycle
    out = np.full(values.shape, np.nan + 1j * np.nan, dtype=complex)
    weights = np.exp(-2j * np.pi * np.arange(n) / n)
    scale = np.sqrt(2) / n
    for end in range(n - 1, len(values)):
        start = end - n + 1
        relative_phasor = scale * (weights @ values[start : end + 1])
        # The weights start at the window origin; rotate back to global t=0.
        start_phase = 2 * np.pi * config.frequency_hz * start / config.sample_rate_hz
        out[end] = relative_phasor * np.exp(-1j * start_phase)
    return out[:, 0] if np.asarray(samples).ndim == 1 else out


def window_misfit(samples: np.ndarray, phasors: np.ndarray, config: RelayConfig) -> np.ndarray:
    """RMS of what the fitted sinusoid does not explain, as a fraction of the window's RMS."""
    values = np.asarray(samples, dtype=float)
    n = config.samples_per_cycle
    out = np.full(len(values), np.nan)
    mean_square = np.convolve(values**2, np.ones(n) / n, "valid")
    unexplained = np.maximum(mean_square - np.abs(phasors[n - 1:])**2, 0.0)
    out[n - 1:] = np.sqrt(unexplained / np.maximum(mean_square, 1e-30))
    return out


def _abc_phases(rms_phasor: complex) -> np.ndarray:
    return np.array([rms_phasor,
                     rms_phasor * np.exp(-2j * np.pi / 3),
                     rms_phasor * np.exp(2j * np.pi / 3)])


def _waveforms(scenario: Scenario) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    cfg = scenario.config
    dt = 1 / cfg.sample_rate_hz
    t = np.arange(0, scenario.duration_s, dt)
    v = np.empty((len(t), 3), dtype=float)
    i = np.empty((len(t), 3), dtype=float)
    pre_v = _abc_phases(complex(scenario.prefault_voltage_v_rms, 0))
    pre_i = _abc_phases(complex(scenario.prefault_current_a_rms, 0))
    if scenario.fault_fraction is None:
        post_v, post_i = pre_v, pre_i
    else:
        z_fault = scenario.fault_fraction * cfg.line_impedance_ohm + scenario.fault_resistance_ohm
        post_i = _abc_phases(complex(scenario.fault_current_a_rms, 0))
        post_v = post_i * z_fault
    omega = 2 * np.pi * cfg.frequency_hz
    for idx, ph in enumerate((0, -2 * np.pi / 3, 2 * np.pi / 3)):
        use_fault = t >= scenario.fault_time_s
        vphasor = np.where(use_fault, post_v[idx], pre_v[idx])
        iphasor = np.where(use_fault, post_i[idx], pre_i[idx])
        v[:, idx] = np.sqrt(2) * np.real(vphasor * np.exp(1j * omega * t))
        i[:, idx] = np.sqrt(2) * np.real(iphasor * np.exp(1j * omega * t))
    return t, v, i


def classify_zone(z: complex, config: RelayConfig) -> int | None:
    for zone in config.zones:
        if mho_contains(z, zone.reach_ohms):
            return zone.number
    return None


def simulate(scenario: Scenario) -> dict[str, Any]:
    """Run waveform generation, Fourier estimation, mho zones, and zone timer logic."""
    return run_relay(scenario, *_waveforms(scenario))


def run_relay(scenario: Scenario, t: np.ndarray, voltage: np.ndarray, current: np.ndarray) -> dict[str, Any]:
    """Apply the relay to sampled phase voltages and currents, shaped (sample, phase)."""
    v_ph = sliding_phasors(voltage, scenario.config)
    i_ph = sliding_phasors(current, scenario.config)
    valid = np.isfinite(v_ph[:, 0].real) & np.isfinite(i_ph[:, 0].real)
    impedance = np.full(len(t), np.nan + 1j * np.nan, dtype=complex)
    valid &= np.abs(i_ph[:, 0]) > 1e-9  # avoid division by zero; supervision is below
    impedance[valid] = v_ph[valid, 0] / i_ph[valid, 0]

    # A phasor is settled when its window fits one sinusoid, or when a full cycle has passed
    # since the misfit began, so that lasting distortion delays a trip but cannot block it.
    cfg = scenario.config
    misfit = np.fmax(window_misfit(voltage[:, 0], v_ph[:, 0], cfg),
                     window_misfit(current[:, 0], i_ph[:, 0], cfg))
    settled = np.zeros(len(t), dtype=bool)
    unsettled_for = 0
    for idx in range(cfg.samples_per_cycle - 1, len(t)):
        unsettled_for = unsettled_for + 1 if misfit[idx] > cfg.max_window_misfit else 0
        settled[idx] = unsettled_for == 0 or unsettled_for > cfg.samples_per_cycle

    # Every zone has its own timer, which runs while the impedance is inside that zone.
    # An unsettled phasor neither starts nor resets a timer, and cannot cause a trip.
    pickup = np.zeros(len(t), dtype=int)
    trip_zone: int | None = None
    trip_time_s: float | None = None
    pickup_since: dict[int, float | None] = {zone.number: None for zone in cfg.zones}
    for idx in range(cfg.samples_per_cycle - 1, len(t)):
        if abs(i_ph[idx, 0]) < cfg.min_current_a_rms:
            pickup_since = dict.fromkeys(pickup_since)
            continue
        if not settled[idx]:
            pickup[idx] = pickup[idx - 1]
            continue
        pickup[idx] = classify_zone(impedance[idx], cfg) or 0
        for zone in cfg.zones:
            if not mho_contains(impedance[idx], zone.reach_ohms):
                pickup_since[zone.number] = None
                continue
            if pickup_since[zone.number] is None:
                pickup_since[zone.number] = t[idx]
            if t[idx] - pickup_since[zone.number] + 1e-12 >= zone.delay_s:
                trip_zone, trip_time_s = zone.number, float(t[idx])
                break
        if trip_zone is not None:
            break

    return {
        "scenario": scenario.name,
        "trip": trip_zone is not None,
        "trip_zone": trip_zone,
        "trip_time_s": trip_time_s,
        "fault_time_s": scenario.fault_time_s if scenario.fault_fraction is not None else None,
        "trip_latency_from_fault_s": (trip_time_s - scenario.fault_time_s)
            if trip_time_s is not None and scenario.fault_fraction is not None else None,
        "frequency_hz": scenario.config.frequency_hz,
        "sample_rate_hz": scenario.config.sample_rate_hz,
        "samples_per_cycle": scenario.config.samples_per_cycle,
        "line_impedance_ohm": _complex_json(scenario.config.line_impedance_ohm),
        "zones": [{"number": z.number, "reach_ohm": _complex_json(z.reach_ohms), "delay_s": z.delay_s}
                  for z in scenario.config.zones],
        "time_s": t,
        "voltage_v": voltage,
        "current_a": current,
        "voltage_phasor_v": v_ph,
        "current_phasor_a": i_ph,
        "impedance_ohm": impedance,
        "phasor_settled": settled,
        "pickup_zone": pickup,
    }


def _complex_json(value: complex) -> dict[str, float]:
    return {"r": float(value.real), "x": float(value.imag)}


def load_scenario(path: str | Path) -> Scenario:
    data = json.loads(Path(path).read_text())
    cfg_data = data["relay"]
    config = RelayConfig(
        frequency_hz=float(cfg_data["frequency_hz"]),
        sample_rate_hz=float(cfg_data["sample_rate_hz"]),
        line_impedance_ohm=complex(*cfg_data["line_impedance_ohm"]),
        zones=tuple(Zone(int(z["number"]), complex(*z["reach_ohm"]), float(z["delay_s"]))
                    for z in cfg_data["zones"]),
        **{key: float(cfg_data[key]) for key in ("min_current_a_rms", "max_window_misfit") if key in cfg_data},
    )
    return Scenario(
        name=str(data["name"]), duration_s=float(data["duration_s"]),
        fault_time_s=float(data["fault_time_s"]),
        fault_fraction=None if data["fault_fraction"] is None else float(data["fault_fraction"]),
        fault_resistance_ohm=float(data["fault_resistance_ohm"]),
        fault_current_a_rms=float(data["fault_current_a_rms"]),
        prefault_voltage_v_rms=float(data["prefault_voltage_v_rms"]),
        prefault_current_a_rms=float(data["prefault_current_a_rms"]), config=config,
    )
