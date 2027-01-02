from __future__ import annotations

from dataclasses import dataclass, fields, replace
import math

import numpy as np

Q = 1.602176634e-19
KB = 1.380649e-23
HBAR = 1.054571817e-34
H = 2 * math.pi * HBAR
M0 = 9.1093837015e-31
EPS0 = 8.8541878128e-12
SILICON_K = 11.7


@dataclass(frozen=True)
class FinFET:
    channel_length_nm: float = 7.0
    fin_height_nm: float = 40.0
    fin_thickness_nm: float = 4.0
    gate_oxide_thickness_nm: float = 1.3
    gate_oxide_k: float = 20.0
    barrier_ev: float = 0.55  # from the source's electrons to the top of a long channel's barrier, gate at 0 V
    source_fermi_ev: float = 0.10  # how far the source is filled above its band edge
    transport_mass_ratio: float = 0.20
    valley_count: int = 2
    vdd_v: float = 0.7
    temperature_k: float = 300.0
    gate_voltage_v: float = 0.0
    gate_overlap_nm: float = 2.0  # drain under the gate edge
    oxide_barrier_ev: float = 1.5
    oxide_tunnel_mass_ratio: float = 0.2
    gate_current_reference_a_per_cm2: float = 1.0  # measured or assumed at the next two values
    gate_reference_voltage_v: float = 0.7
    gate_reference_thickness_nm: float = 1.3

    def validate(self) -> None:
        for item in fields(self):
            if not math.isfinite(getattr(self, item.name)):
                raise ValueError(f"{item.name} must be a finite number")
        for item in fields(self):
            if item.name != "gate_voltage_v" and getattr(self, item.name) <= 0:
                raise ValueError(f"{item.name} must be positive")
        if self.channel_length_nm > 20:
            raise ValueError("this profiler is for channels below 10 nm; up to 20 nm is allowed for comparison")
        if self.valley_count != int(self.valley_count):
            raise ValueError("valley_count must be a whole number")
        if not 1 <= self.gate_oxide_k <= 40:
            raise ValueError("oxide dielectric constant is outside its supported range")
        if not 0 <= self.gate_voltage_v < self.barrier_ev:
            raise ValueError("gate voltage must be at least zero and below the barrier: this model is for a transistor that is off")

    @property
    def width_um(self) -> float:
        """Gate wraps both sides and the top of the fin."""
        return (2 * self.fin_height_nm + self.fin_thickness_nm) * 1e-3

    @property
    def natural_length_nm(self) -> float:
        """Distance over which source and drain reach into the channel (double gate, Suzuki)."""
        t, d = self.fin_thickness_nm, self.gate_oxide_thickness_nm
        ratio = self.gate_oxide_k / SILICON_K
        return math.sqrt(t * d / (2 * ratio) * (1 + ratio * t / (4 * d)))


def barrier_profile(device: FinFET, points: int = 801) -> tuple[np.ndarray, np.ndarray]:
    """Position (m) and band edge (eV, zero at the source's Fermi level) along the channel.

    The gate holds up a barrier. Source and drain pull it down from both ends, over the natural length.
    """
    length, scale = device.channel_length_nm, device.natural_length_nm
    x = np.linspace(0.0, length, points)
    top = device.barrier_ev - device.gate_voltage_v
    at_source = top + device.source_fermi_ev
    at_drain = at_source + device.vdd_v
    pull = (at_source * np.sinh((length - x) / scale) + at_drain * np.sinh(x / scale)) / math.sinh(length / scale)
    return x * 1e-9, top - pull


def wkb_transmission(barrier_ev: np.ndarray, position_m: np.ndarray, energy_ev: np.ndarray | float, mass_ratio: float) -> np.ndarray:
    """Chance of tunneling at each energy. Above the barrier it is one."""
    energy = np.atleast_1d(np.asarray(energy_ev, dtype=float))
    above = np.sqrt(np.maximum(barrier_ev[None, :] - energy[:, None], 0.0))
    path = np.sum((above[:, 1:] + above[:, :-1]) / 2 * np.diff(position_m), axis=1)
    return np.exp(-2.0 * math.sqrt(2.0 * mass_ratio * M0 * Q) / HBAR * path)


def _modes(energy_ev: np.ndarray, temperature_k: float, mass_ratio: float) -> np.ndarray:
    """Filled states per meter of width at this energy along the channel, summed over motion across it."""
    thermal = KB * temperature_k
    s = np.linspace(0.0, 1.0, 401)
    limit = np.sqrt(np.maximum(-energy_ev * Q / thermal, 0.0) + 40.0)  # beyond this, occupation is below e^-40
    u = limit[:, None] * s[None, :]
    filled = 1.0 / (1.0 + np.exp(np.clip(energy_ev[:, None] * Q / thermal + u**2, -700, 700)))
    weight = np.full(401, 2.0)
    weight[1:-1:2] = 4.0
    weight[0] = weight[-1] = 1.0
    integral = 2.0 * np.sum(filled * weight, axis=1) * (1.0 / 400) / 3.0 * limit
    return math.sqrt(2.0 * mass_ratio * M0 * thermal) / HBAR / (2 * math.pi) * integral


def channel_currents(device: FinFET) -> dict[str, float]:
    """Source-to-drain current over the barrier and through it, from Landauer's formula without scattering."""
    device.validate()
    x, barrier = barrier_profile(device)
    top = max(float(barrier.max()), -device.source_fermi_ev)
    below = np.linspace(-device.source_fermi_ev, top, 601)
    over = np.linspace(top, top + 30 * KB * device.temperature_k / Q, 601)

    def flow(energy: np.ndarray, chance: np.ndarray | float) -> float:
        if energy[-1] <= energy[0]:
            return 0.0
        net = (_modes(energy, device.temperature_k, device.transport_mass_ratio)
               - _modes(energy + device.vdd_v, device.temperature_k, device.transport_mass_ratio))
        y = chance * net
        return float(np.sum((y[1:] + y[:-1]) / 2) * (energy[1] - energy[0]))

    scale = 2 * device.valley_count * Q**2 / H * device.width_um * 1e-6
    tunneled = flow(below, wkb_transmission(barrier, x, below, device.transport_mass_ratio))
    return {"over_a": scale * flow(over, 1.0), "through_a": scale * tunneled, "barrier_ev": top}


def gate_current(device: FinFET) -> float:
    """Tunneling between the gate edge and the drain under it, scaled from one reference value.

    With the transistor off, the channel itself has almost no voltage across its insulation.
    """
    device.validate()

    def chance(thickness_nm: float, voltage: float) -> float:
        x = np.linspace(0.0, thickness_nm * 1e-9, 401)
        slope = device.oxide_barrier_ev - voltage * x / x[-1]
        return float(wkb_transmission(slope, x, 0.0, device.oxide_tunnel_mass_ratio)[0])

    across = device.vdd_v - device.gate_voltage_v
    if across <= 0:
        return 0.0
    density = (device.gate_current_reference_a_per_cm2 * across / device.gate_reference_voltage_v
               * chance(device.gate_oxide_thickness_nm, across)
               / chance(device.gate_reference_thickness_nm, device.gate_reference_voltage_v))
    return density * 1e-8 * device.width_um * device.gate_overlap_nm * 1e-3


PATHS = {"subthreshold_a": "over the barrier", "source_drain_tunneling_a": "through the barrier",
         "gate_direct_tunneling_a": "through the gate insulation"}


def leakage_components(device: FinFET) -> dict[str, float | str]:
    channel, gate = channel_currents(device), gate_current(device)
    parts = {"subthreshold_a": channel["over_a"], "source_drain_tunneling_a": channel["through_a"], "gate_direct_tunneling_a": gate}
    total = sum(parts.values())
    return {**parts, "total_leakage_a": total, "static_power_w": device.vdd_v * total,
            "leakage_na_per_um": 1e9 * total / device.width_um, "barrier_ev": channel["barrier_ev"],
            "largest_path": PATHS[max(parts, key=parts.get)]}


def swing_mv_per_decade(device: FinFET, step_v: float = 0.01) -> float:
    """Gate voltage needed to change the channel current tenfold. The ideal is 60 mV at room temperature."""
    low, high = (sum(channel_currents(replace(device, gate_voltage_v=device.gate_voltage_v + v))[k] for k in ("over_a", "through_a"))
                 for v in (0.0, step_v))
    return 1000 * step_v / math.log10(high / low)


def sweep(lengths_nm: list[float], temperatures_k: list[float], base: FinFET) -> list[dict]:
    return [{"channel_length_nm": float(length), "temperature_k": float(temp),
             **leakage_components(replace(base, channel_length_nm=float(length), temperature_k=float(temp)))}
            for length in lengths_nm for temp in temperatures_k]
