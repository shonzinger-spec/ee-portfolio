"""Frequency-domain lumped PDN model; not a field solver or board extractor."""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Any

import numpy as np


@dataclass(frozen=True)
class Capacitor:
    name: str
    capacitance_f: float
    esr_ohm: float
    esl_h: float
    mount_loop_h: float = 0.0
    count: int = 1
    layer: str = "unspecified"

    def __post_init__(self) -> None:
        if not self.name or not self.layer:
            raise ValueError("capacitor name and layer must be non-empty")
        if not all(math.isfinite(v) for v in (self.capacitance_f, self.esr_ohm, self.esl_h, self.mount_loop_h)):
            raise ValueError("capacitor values must be finite")
        if self.capacitance_f <= 0 or self.esr_ohm <= 0 or self.esl_h < 0 or self.mount_loop_h < 0 or self.count < 1:
            raise ValueError("C and ESR must be positive; inductances non-negative; count >= 1")


@dataclass(frozen=True)
class Network:
    capacitors: tuple[Capacitor, ...]
    plane_esr_ohm: float
    plane_loop_h: float
    plane_capacitance_f: float
    f_min_hz: float = 1e3
    f_max_hz: float = 1e9
    points_per_decade: int = 200
    target_impedance_ohm: float | None = None

    def __post_init__(self) -> None:
        if not self.capacitors:
            raise ValueError("network needs at least one decoupling capacitor")
        if not all(math.isfinite(v) for v in (self.plane_esr_ohm, self.plane_loop_h, self.plane_capacitance_f, self.f_min_hz, self.f_max_hz)):
            raise ValueError("network values must be finite")
        if self.plane_esr_ohm <= 0 or self.plane_loop_h < 0 or self.plane_capacitance_f <= 0:
            raise ValueError("plane ESR/C must be positive and loop inductance non-negative")
        if self.f_min_hz <= 0 or self.f_max_hz <= self.f_min_hz or self.f_max_hz > 1e9:
            raise ValueError("require 0 < f_min < f_max <= 1 GHz")
        if self.points_per_decade < 20:
            raise ValueError("points_per_decade must be >= 20")
        if self.target_impedance_ohm is not None and (not math.isfinite(self.target_impedance_ohm) or self.target_impedance_ohm <= 0):
            raise ValueError("target impedance must be finite and positive")


def demo_network() -> Network:
    """Synthetic stack-up and capacitors, for demonstration only."""
    return Network(
        capacitors=(
            Capacitor("bulk_22uF", 22e-6, 0.018, 0.9e-9, 0.35e-9, 1, "L1-L8 local"),
            Capacitor("mid_1uF", 1e-6, 0.012, 0.45e-9, 0.25e-9, 2, "L1-L8 local"),
            Capacitor("hf_100nF", 100e-9, 0.025, 0.3e-9, 0.18e-9, 4, "L1-L8 local"),
            Capacitor("hf_10nF", 10e-9, 0.04, 0.25e-9, 0.15e-9, 2, "L1-L8 local"),
        ),
        plane_esr_ohm=0.002,
        plane_loop_h=0.12e-9,
        plane_capacitance_f=3.3e-9,
        target_impedance_ohm=0.05,
    )


def impedance(frequency_hz: np.ndarray, resistance_ohm: float, inductance_h: float, capacitance_f: float) -> np.ndarray:
    """Series RLC impedance for positive frequencies."""
    w = 2 * np.pi * frequency_hz
    return resistance_ohm + 1j * (w * inductance_h - 1 / (w * capacitance_f))


def analyze(network: Network) -> dict[str, Any]:
    decades = math.log10(network.f_max_hz / network.f_min_hz)
    count = int(math.ceil(decades * network.points_per_decade)) + 1
    f = np.geomspace(network.f_min_hz, network.f_max_hz, count)
    total_admittance = 1 / impedance(f, network.plane_esr_ohm, network.plane_loop_h, network.plane_capacitance_f)
    branches: dict[str, np.ndarray] = {}
    for cap in network.capacitors:
        z = impedance(f, cap.esr_ohm, cap.esl_h + cap.mount_loop_h, cap.capacitance_f) / cap.count
        branches[cap.name] = z
        total_admittance += 1 / z
    z_total = 1 / total_admittance
    magnitude = np.abs(z_total)
    # A local sampled maximum is only a screening candidate. Require >= 1 dB
    # prominence over the larger neighbor to avoid annotating numerical ripples.
    candidate = np.flatnonzero((magnitude[1:-1] > magnitude[:-2]) & (magnitude[1:-1] >= magnitude[2:])) + 1
    peaks = []
    for i in candidate:
        neighbor = max(magnitude[i - 1], magnitude[i + 1])
        prominence_db = 20 * math.log10(magnitude[i] / neighbor)
        if prominence_db >= 1.0:
            peaks.append({"frequency_hz": float(f[i]), "impedance_ohm": float(magnitude[i]), "prominence_db": prominence_db,
                          "over_target": bool(network.target_impedance_ohm is not None and magnitude[i] > network.target_impedance_ohm)})
    return {"frequency_hz": f, "impedance_ohm": magnitude, "impedance_complex": z_total,
            "branch_impedances": branches, "peaks": peaks, "target_impedance_ohm": network.target_impedance_ohm}


def summary(network: Network, result: dict[str, Any]) -> dict[str, Any]:
    i_max = int(np.argmax(result["impedance_ohm"]))
    f = result["frequency_hz"]
    z = result["impedance_ohm"]
    return {
        "model": "lumped_parallel_series_RLC_screening_model",
        "claim_boundary": "Synthetic or user-specified lumped values only; not geometry extraction, a distributed plane solver, or sign-off PI/EMI analysis.",
        "frequency_range_hz": [float(f[0]), float(f[-1])],
        "sample_count": int(len(f)),
        "peak_candidates": result["peaks"],
        "global_sampled_maximum": {"frequency_hz": float(f[i_max]), "impedance_ohm": float(z[i_max])},
        "sampled_target_exceedance_fraction": None if network.target_impedance_ohm is None else float(np.mean(z > network.target_impedance_ohm)),
        "capacitors": [cap.__dict__ for cap in network.capacitors],
        "plane": {"esr_ohm": network.plane_esr_ohm, "loop_inductance_h": network.plane_loop_h,
                  "interplane_capacitance_f": network.plane_capacitance_f},
    }
