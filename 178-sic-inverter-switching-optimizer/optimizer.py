"""How the gate resistor of a silicon-carbide inverter trades switching loss against voltage spikes.

A reduced model with invented values. It is not a model of a real transistor.
"""

from __future__ import annotations

import argparse
import csv
from dataclasses import asdict, dataclass, fields
import json
import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from scipy.linalg import expm
from scipy.optimize import brentq


def _check(item: object, zero_allowed: tuple[str, ...] = (), any_sign: tuple[str, ...] = ()) -> None:
    for f in fields(item):
        value = getattr(item, f.name)
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            raise ValueError(f"{f.name} must be a finite number")
        if f.name not in any_sign and (value < 0 or value == 0 and f.name not in zero_allowed):
            raise ValueError(f"{f.name} must be positive")


@dataclass(frozen=True)
class Device:
    vds_rating_v: float = 1200.0
    rds_on_ohm: float = 0.018
    gate_source_charge_c: float = 80e-9  # from 0 V up to the plateau
    miller_charge_c: float = 55e-9  # while the drain voltage changes
    total_gate_charge_c: float = 190e-9  # for the full gate swing
    gate_on_v: float = 15.0
    gate_off_v: float = -4.0
    gate_threshold_v: float = 3.0
    gate_plateau_v: float = 8.0
    driver_resistance_ohm: float = 1.0
    internal_gate_resistance_ohm: float = 1.2
    coss_effective_f: float = 650e-12
    recovery_charge_c: float = 120e-9  # of the opposite diode, at the current below
    recovery_reference_current_a: float = 50.0

    def __post_init__(self) -> None:
        _check(self, ("recovery_charge_c",), ("gate_off_v",))
        if not self.gate_off_v < self.gate_threshold_v < self.gate_plateau_v < self.gate_on_v:
            raise ValueError("gate voltages must rise in the order off, threshold, plateau, on")
        if self.total_gate_charge_c < self.gate_source_charge_c + self.miller_charge_c:
            raise ValueError("total_gate_charge_c must cover the two other gate charges")


@dataclass(frozen=True)
class Layout:
    commutation_inductance_h: float = 30e-9
    commutation_resistance_ohm: float = 0.025

    def __post_init__(self) -> None:
        _check(self, ("commutation_resistance_ohm",))


@dataclass(frozen=True)
class Inverter:
    dc_bus_v: float = 800.0
    phase_current_peak_a: float = 90.0
    switching_frequency_hz: float = 20_000.0
    parallel_lanes: int = 2  # half-bridges that share the current of one phase
    max_voltage_fraction: float = 0.70
    max_dvdt_v_per_ns: float = 100.0

    def __post_init__(self) -> None:
        _check(self)
        if not isinstance(self.parallel_lanes, int):
            raise ValueError("parallel_lanes must be a whole number")
        if self.max_voltage_fraction > 1:
            raise ValueError("max_voltage_fraction must be at most 1")


@dataclass(frozen=True)
class Edges:
    """Times the gate circuit needs."""
    current_rise_s: float
    voltage_fall_s: float
    voltage_rise_s: float
    current_fall_s: float


def gate_edges(d: Device, resistor_ohm: float) -> Edges:
    total = resistor_ohm + d.driver_resistance_ohm + d.internal_gate_resistance_ohm
    between = d.gate_source_charge_c * (1 - d.gate_threshold_v / d.gate_plateau_v)  # charge from threshold to plateau
    middle = (d.gate_threshold_v + d.gate_plateau_v) / 2
    return Edges(between * total / (d.gate_on_v - middle), d.miller_charge_c * total / (d.gate_on_v - d.gate_plateau_v),
                 d.miller_charge_c * total / (d.gate_plateau_v - d.gate_off_v), between * total / (middle - d.gate_off_v))


@dataclass(frozen=True)
class Ringing:
    """Turn-off after the voltage has reached the bus, for 1 A. The circuit is linear, so everything scales with the current."""
    time_s: np.ndarray
    voltage_ohm: np.ndarray  # drain voltage above the bus, per ampere
    channel: np.ndarray  # current still in the transistor, per ampere
    peak_ohm: float
    slope_ohm_per_s: float
    overlap_ohm_s: float


def ring(d: Device, layout: Layout, fall_s: float, points: int = 400) -> Ringing:
    """The transistor current falls in a straight line. The difference to the loop current charges the output capacitance."""
    inductance, capacitance, r = layout.commutation_inductance_h, d.coss_effective_f, layout.commutation_resistance_ohm
    # State: loop current, voltage above the bus, transistor current, its rate of change.
    a = np.array([[-r / inductance, -1 / inductance, 0, 0], [1 / capacitance, 0, -1 / capacitance, 0], [0, 0, 0, 1], [0, 0, 0, 0]])
    period = 2 * math.pi * math.sqrt(inductance * capacitance)
    steps = (fall_s / points, 4 * period / (2 * points))
    states, x = [], np.array([1.0, 0.0, 1.0, -1 / fall_s])
    for step, count in zip(steps, (points, 2 * points)):
        move = expm(a * step)
        for _ in range(count):
            states.append(x)
            x = move @ x
        x = np.array([x[0], x[1], 0.0, 0.0])
    states = np.array([*states, x])
    t = np.r_[np.arange(points) * steps[0], fall_s + np.arange(2 * points + 1) * steps[1]]
    voltage, channel = states[:, 1], np.maximum(states[:, 2], 0)
    slope = np.abs(states[:, 0] - states[:, 2]) / capacitance
    return Ringing(t, voltage, channel, float(voltage.max()), float(slope.max()), float(np.trapezoid(voltage * channel, t)))


def switching_energy(d: Device, layout: Layout, v: float, current_a: np.ndarray, e: Edges, r: Ringing) -> tuple[np.ndarray, np.ndarray]:
    """Loss of one turn-on and one turn-off at these currents."""
    i = np.asarray(current_a, dtype=float)
    stored = d.coss_effective_f * v**2  # half in each of the two transistors of a half-bridge
    # Turn-on: the current rises while the loop inductance takes part of the voltage, then the voltage falls. The diode's
    # recovery charge and the charge of both output capacitances flow through the transistor too.
    drop = np.minimum(layout.commutation_inductance_h * i / e.current_rise_s, v)
    on = (v - drop) * i * e.current_rise_s / 2 + v * i * e.voltage_fall_s / 2 + v * d.recovery_charge_c * i / d.recovery_reference_current_a + stored
    # Turn-off: part of the load current charges the capacitances. At small current they alone set the speed, and nothing is lost.
    off = np.maximum(0, v * i * e.voltage_rise_s / 2 - stored) + v * i * e.current_fall_s / 2 + i**2 * r.overlap_ohm_s
    return on, off


def evaluate(resistor_ohm: float, d: Device, layout: Layout, inv: Inverter, angles: int = 90) -> dict:
    """Losses over a whole sine wave; spikes at its peak, where they are worst."""
    e = gate_edges(d, resistor_ohm)
    r = ring(d, layout, e.current_fall_s)
    v, peak = inv.dc_bus_v, inv.phase_current_peak_a / inv.parallel_lanes
    current = peak * np.sin((np.arange(angles) + .5) * math.pi / angles)
    on, off = (float(x.mean()) for x in switching_energy(d, layout, v, current, e, r))
    half_bridges = 3 * inv.parallel_lanes
    # In each half-bridge one transistor switches against the load current per period. Its partner changes at almost zero voltage.
    switching = half_bridges * inv.switching_frequency_hz * (on + off)
    gate = 2 * half_bridges * inv.switching_frequency_hz * d.total_gate_charge_c * (d.gate_on_v - d.gate_off_v)
    conduction = 1.5 * inv.phase_current_peak_a**2 * d.rds_on_ohm / inv.parallel_lanes
    rise = max(e.voltage_rise_s, 2 * d.coss_effective_f * v / peak)
    slopes = {"turn_on_v_per_ns": v / e.voltage_fall_s / 1e9, "turn_off_v_per_ns": v / rise / 1e9, "ringing_v_per_ns": peak * r.slope_ohm_per_s / 1e9}
    peak_v, limit = v + peak * r.peak_ohm, d.vds_rating_v * inv.max_voltage_fraction
    return {"gate_resistance_ohm": resistor_ohm, "peak_vds_v": peak_v, "voltage_limit_v": limit, **slopes, "fastest_v_per_ns": max(slopes.values()),
            "current_fall_ns": e.current_fall_s * 1e9, "turn_on_energy_mj": on * 1e3, "turn_off_energy_mj": off * 1e3, "switching_loss_w": switching, "gate_loss_w": gate,
            "conduction_loss_w": conduction, "total_loss_w": switching + gate + conduction,
            "allowed": bool(peak_v <= limit * (1 + 1e-9) and max(slopes.values()) <= inv.max_dvdt_v_per_ns * (1 + 1e-9))}


def smallest_allowed(rows: list[dict], d: Device, layout: Layout, inv: Inverter) -> dict | None:
    """Losses only grow with the resistor, so the best one is the smallest that keeps both limits. Found between the swept values."""
    k = next((k for k, r in enumerate(rows) if r["allowed"]), None)
    if k is None:
        return None
    if k == 0:
        return rows[0]
    def excess(resistor: float) -> float:
        r = evaluate(resistor, d, layout, inv, 1)
        return max(r["peak_vds_v"] / r["voltage_limit_v"], r["fastest_v_per_ns"] / inv.max_dvdt_v_per_ns) - 1
    return evaluate(brentq(excess, rows[k - 1]["gate_resistance_ohm"], rows[k]["gate_resistance_ohm"], xtol=1e-9), d, layout, inv)


def sweep(resistors_ohm: np.ndarray, d: Device = Device(), layout: Layout = Layout(), inv: Inverter = Inverter()) -> tuple[list[dict], dict | None]:
    values = np.asarray(resistors_ohm, dtype=float)
    if values.ndim != 1 or len(values) < 2 or not np.isfinite(values).all() or values[0] < 0 or np.any(np.diff(values) <= 0):
        raise ValueError("resistor values must be at least two rising numbers of at least 0")
    rows = [evaluate(float(v), d, layout, inv) for v in values]
    return rows, smallest_allowed(rows, d, layout, inv)


def turn_off_waveform(resistor_ohm: float, d: Device, layout: Layout, inv: Inverter) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Time, drain voltage and transistor current at the peak of the phase current."""
    e = gate_edges(d, resistor_ohm)
    r = ring(d, layout, e.current_fall_s)
    v, i = inv.dc_bus_v, inv.phase_current_peak_a / inv.parallel_lanes
    rise = max(e.voltage_rise_s, 2 * d.coss_effective_f * v / i)
    channel = i - 2 * d.coss_effective_f * v / rise
    return np.r_[0, rise * .999, rise + r.time_s], np.r_[0, v * .999, v + i * r.voltage_ohm], np.r_[channel, channel, i * r.channel]


def plot(rows: list[dict], best: dict | None, d: Device, layout: Layout, inv: Inverter, path: Path) -> None:
    x = [r["gate_resistance_ohm"] for r in rows]
    fig, ax = plt.subplots(2, 2, figsize=(11, 7.5))
    (losses, wave), (spike, slope) = ax
    losses.stackplot(x, *([r[k] for r in rows] for k in ("conduction_loss_w", "gate_loss_w", "switching_loss_w")), labels=["conduction", "gate drive", "switching"], colors=["#9aa5b1", "#8fb8de", "#165d9c"])
    losses.set(ylabel="Loss of the inverter (W)", title="A larger resistor costs more loss")
    spike.plot(x, [r["peak_vds_v"] for r in rows], "o-", ms=4, color="#c65336", label="highest drain voltage")
    spike.axhline(rows[0]["voltage_limit_v"], color="#c65336", ls=":", label="limit")
    spike.set(ylabel="Voltage (V)", title="... and lowers the voltage spike")
    for key, name in (("turn_on_v_per_ns", "turn-on"), ("turn_off_v_per_ns", "turn-off"), ("ringing_v_per_ns", "ringing")):
        slope.plot(x, [r[key] for r in rows], "o-", ms=3, label=name)
    slope.axhline(inv.max_dvdt_v_per_ns, color="k", ls=":", label="limit")
    slope.set(ylabel="Voltage change (V/ns)", title="... and the speed of the voltage")
    for a in (losses, spike, slope):
        a.set_xlabel("Gate resistor (Ω)")
        if best:
            a.axvline(best["gate_resistance_ohm"], color="k", ls="--", lw=1, label=f"best: {best['gate_resistance_ohm']:.2f} Ω")
    shown = best["gate_resistance_ohm"] if best else x[-1]
    for resistor, color in ((x[0], "#e0a08e"), (shown, "#c65336")):
        t, v, i = turn_off_waveform(resistor, d, layout, inv)
        wave.plot(t * 1e9, v, color=color, label=f"voltage, {resistor:.2f} Ω")
    wave.plot(t * 1e9, 10 * i, color="#165d9c", label=f"10 × current (A), {shown:.2f} Ω")
    wave.set(xlabel="Time (ns)", ylabel="Voltage (V)", title="Turn-off at the peak of the phase current")
    for a in ax.flat:
        a.grid(alpha=.3)
        a.legend(fontsize=8)
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=150)
    plt.close(fig)


def write_results(out: Path, rows: list[dict], best: dict | None, d: Device, layout: Layout, inv: Inverter) -> None:
    out.mkdir(parents=True, exist_ok=True)
    with (out / "sweep.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, rows[0], lineterminator="\n")
        w.writeheader()
        w.writerows({k: v if isinstance(v, bool) else f"{v:.7g}" for k, v in r.items()} for r in rows)
    if best:
        with (out / "turn_off.csv").open("w", newline="") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(["time_ns", "vds_v", "current_a"])
            w.writerows([f"{x:.7g}" for x in row] for row in zip(*(a * s for a, s in zip(turn_off_waveform(best["gate_resistance_ohm"], d, layout, inv), (1e9, 1, 1)))))
    summary = {"claim_boundary": "Synthetic reduced model; not a double-pulse test, SPICE model or gate-driver approval.", "smallest_allowed_resistor": best,
               "device": asdict(d), "layout": asdict(layout), "inverter": asdict(inv)}
    (out / "summary.json").write_text(json.dumps(summary, indent=2, allow_nan=False) + "\n")
    plot(rows, best, d, layout, inv, out / "gate_resistance_sweep.png")


def load(path: str | Path) -> tuple[Device, Layout, Inverter]:
    raw = json.loads(Path(path).read_text())
    parts = {"device": Device, "layout": Layout, "inverter": Inverter}
    if unknown := set(raw) - set(parts):
        raise ValueError(f"unknown section: {', '.join(sorted(unknown))}")
    return tuple(kind(**raw.get(name, {})) for name, kind in parts.items())


def main() -> None:
    parser = argparse.ArgumentParser(description="Sweep the gate resistor of a silicon-carbide inverter.")
    parser.add_argument("--config", type=Path, default=Path(__file__).with_name("examples") / "demo.json")
    parser.add_argument("--out", type=Path, default=Path("output/demo"))
    parser.add_argument("--points", type=int, default=24)
    parser.add_argument("--rg-min", type=float, default=0.5)
    parser.add_argument("--rg-max", type=float, default=12.0)
    args = parser.parse_args()
    try:
        parts = load(args.config)
        rows, best = sweep(np.linspace(args.rg_min, args.rg_max, max(args.points, 0)), *parts)
    except (OSError, ValueError, TypeError) as error:
        parser.error(str(error))
    write_results(args.out, rows, best, *parts)
    if best:
        print(f"smallest allowed resistor {best['gate_resistance_ohm']:.2f} ohm: {best['total_loss_w']:.0f} W, {best['peak_vds_v']:.0f} V, {best['fastest_v_per_ns']:.0f} V/ns")
    else:
        print("no resistor in this range keeps both limits")


if __name__ == "__main__":
    main()
