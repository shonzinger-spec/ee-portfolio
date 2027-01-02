"""Bergeron traveling waves on a lossless line, switched on at a chosen angle of the source voltage."""

from __future__ import annotations

from dataclasses import dataclass, fields, replace
import json
import math
from pathlib import Path
from typing import Any

import numpy as np

PHASE_SHIFT_DEG = (0.0, -120.0, 120.0)


@dataclass(frozen=True)
class LineConfig:
    nominal_voltage_kv_ll_rms: float
    frequency_hz: float
    length_km: float
    propagation_speed_km_s: float
    surge_impedance_ohm: float
    source_resistance_ohm: float
    load_resistance_ohm: float | None  # None: open end
    dt_s: float
    duration_s: float
    close_time_s: float
    insertion_resistance_ohm: float = 0.0  # extra resistor in series at first
    insertion_time_s: float = 0.0  # and how long it stays
    pole_delay_s: tuple[float, float, float] = (0.0, 0.0, 0.0)  # how much later each phase closes

    def __post_init__(self) -> None:
        object.__setattr__(self, "pole_delay_s", tuple(self.pole_delay_s))
        if len(self.pole_delay_s) != 3:
            raise ValueError("pole_delay_s needs three values")
        may_be_zero = ("close_time_s", "insertion_resistance_ohm", "insertion_time_s", "pole_delay_s")
        for item in fields(self):
            value = getattr(self, item.name)
            if item.name == "load_resistance_ohm" and value is None:
                continue
            for v in value if isinstance(value, tuple) else (value,):
                if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or v < 0 or v == 0 and item.name not in may_be_zero:
                    raise ValueError(f"{item.name} must be a positive number")
        for name, value in (("close_time_s", self.close_time_s), ("insertion_time_s", self.insertion_time_s),
                            *(("pole_delay_s", v) for v in self.pole_delay_s), ("the line's travel time", self.one_way_delay_s)):
            if abs(value / self.dt_s - round(value / self.dt_s)) > 1e-6:
                raise ValueError(f"dt_s must divide {name} exactly")
        if self.delay_samples < 1:
            raise ValueError("dt_s must not exceed the line's travel time")
        if self.close_time_s + max(self.pole_delay_s) + self.one_way_delay_s > self.duration_s:
            raise ValueError("the record ends before the first wave reaches the far end")

    @property
    def one_way_delay_s(self) -> float:
        return self.length_km / self.propagation_speed_km_s

    @property
    def delay_samples(self) -> int:
        return self.samples(self.one_way_delay_s)

    def samples(self, time_s: float) -> int:
        return int(round(time_s / self.dt_s))

    @property
    def peak_kv(self) -> float:
        """Normal peak voltage to ground: 1 per unit."""
        return self.nominal_voltage_kv_ll_rms * math.sqrt(2 / 3)


@dataclass(frozen=True)
class Scenario:
    name: str
    closing_angle_deg: float  # of phase A's sine wave at close_time_s
    config: LineConfig

    def __post_init__(self) -> None:
        if not math.isfinite(self.closing_angle_deg) or not 0 <= self.closing_angle_deg < 360:
            raise ValueError("closing angle must be in [0, 360) degrees")


def reflection(resistance_ohm: float | None, surge_impedance_ohm: float) -> float:
    """Share of an arriving voltage wave that is sent back. None is an open end."""
    if surge_impedance_ohm <= 0 or resistance_ohm is not None and resistance_ohm <= 0:
        raise ValueError("impedances must be positive")
    return 1.0 if resistance_ohm is None else (resistance_ohm - surge_impedance_ohm) / (resistance_ohm + surge_impedance_ohm)


def simulate(scenario: Scenario) -> dict[str, Any]:
    """Each phase on its own: a wave leaves the source, arrives one travel time later, and partly comes back."""
    cfg = scenario.config
    n, d, zc = cfg.samples(cfg.duration_s) + 1, cfg.delay_samples, cfg.surge_impedance_ohm
    t = np.arange(n) * cfg.dt_s
    angle = 2 * np.pi * cfg.frequency_hz * (t - cfg.close_time_s) + math.radians(scenario.closing_angle_deg)
    emf = cfg.peak_kv * np.sin(angle[:, None] + np.deg2rad(PHASE_SHIFT_DEG))
    far = reflection(cfg.load_resistance_ohm, zc)
    closes = np.array([cfg.samples(cfg.close_time_s + delay) for delay in cfg.pole_delay_s])
    bypassed = closes + cfg.samples(cfg.insertion_time_s)

    sent = np.zeros((n, 3))  # wave leaving the source end
    returned = np.zeros((n, 3))  # wave arriving back there
    arriving = np.zeros((n, 3))  # wave reaching the far end
    for k in range(n):
        if k >= d:
            arriving[k] = sent[k - d]
            returned[k] = far * arriving[k - d]
        resistance = cfg.source_resistance_ohm + np.where(k < bypassed, cfg.insertion_resistance_ohm, 0.0)
        closed = emf[k] * zc / (resistance + zc) + returned[k] * (resistance - zc) / (resistance + zc)
        sent[k] = np.where(k >= closes, closed, returned[k])  # an open breaker sends everything back

    load_v, load_i = (1 + far) * arriving, (1 - far) * arriving / zc
    sending_v, source_i = sent + returned, (sent - returned) / zc
    between = load_v - np.roll(load_v, -1, axis=1)
    arrivals = closes + d
    peaks = np.max(np.abs(load_v), axis=0)
    return {
        "scenario": scenario.name,
        "nominal_voltage_kv_ll_rms": cfg.nominal_voltage_kv_ll_rms,
        "normal_peak_phase_to_ground_kv": cfg.peak_kv,
        "closing_angle_deg_phase_a": scenario.closing_angle_deg,
        "breaker_close_time_s": cfg.close_time_s,
        "pole_delay_s": list(cfg.pole_delay_s),
        "insertion_resistance_ohm": cfg.insertion_resistance_ohm,
        "insertion_time_s": cfg.insertion_time_s,
        "line_length_km": cfg.length_km,
        "one_way_delay_s": cfg.one_way_delay_s,
        "delay_samples": d,
        "time_step_s": cfg.dt_s,
        "surge_impedance_ohm": zc,
        "source_reflection_coefficient": reflection(cfg.source_resistance_ohm, zc),
        "load_reflection_coefficient": far,
        "first_arrival_time_s": float(t[arrivals.min()]),
        "first_arrival_phase_a_kv": float(load_v[arrivals[0], 0]),
        "peak_phase_to_ground_kv": float(peaks.max()),
        "peak_line_to_line_kv": float(np.max(np.abs(between))),
        "peak_by_phase_per_unit": (peaks / cfg.peak_kv).tolist(),
        "peak_per_unit": float(peaks.max() / cfg.peak_kv),
        "peak_line_to_line_per_unit": float(np.max(np.abs(between)) / (cfg.peak_kv * math.sqrt(3))),
        "time_s": t,
        "breaker_closed": np.arange(n)[:, None] >= closes,
        "source_emf_kv": emf * (np.arange(n)[:, None] >= closes),
        "sending_voltage_kv": sending_v,
        "source_current_ka": source_i,
        "load_voltage_kv": load_v,
        "load_current_ka": load_i,
        "phase_to_phase_voltage_kv": between,
    }


def zero_crossing_delays(cfg: LineConfig) -> tuple[float, float, float]:
    """Delays that close each phase near its own zero when phase A closes at angle 0."""
    return tuple(round(share / cfg.frequency_hz / cfg.dt_s) * cfg.dt_s for share in (0.0, 1 / 3, 1 / 6))


def closing_study(base: Scenario, step_deg: float = 5.0, insertion_ohm: float | None = None, insertion_s: float = 0.01) -> list[dict]:
    """Peaks for every closing angle: plain, with an insertion resistor, and with each phase closed on its own."""
    cfg = replace(base.config, insertion_resistance_ohm=0.0, insertion_time_s=0.0, pole_delay_s=(0.0, 0.0, 0.0))
    resistor = replace(cfg, insertion_resistance_ohm=insertion_ohm or cfg.surge_impedance_ohm,
                       insertion_time_s=round(insertion_s / cfg.dt_s) * cfg.dt_s)
    single = replace(cfg, pole_delay_s=zero_crossing_delays(cfg))
    rows = []
    for angle in np.arange(0.0, 180.0, step_deg):
        plain, soft, staggered = (simulate(Scenario(base.name, float(angle), c)) for c in (cfg, resistor, single))
        a, b, c = plain["peak_by_phase_per_unit"]
        rows.append({"closing_angle_deg": float(angle), "phase_a": a, "phase_b": b, "phase_c": c, "highest": plain["peak_per_unit"],
                     "highest_with_insertion_resistor": soft["peak_per_unit"], "highest_closing_phases_in_turn": staggered["peak_per_unit"]})
    return rows


def load_scenario(path: str | Path) -> Scenario:
    data = json.loads(Path(path).read_text())
    return Scenario(str(data["name"]), float(data["closing_angle_deg"]), LineConfig(**data["line"]))
