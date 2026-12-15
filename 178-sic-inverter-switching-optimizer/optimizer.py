"""Reduced-order SiC inverter switching-loss and gate-resistor sweep model.

The values in the bundled example are synthetic. This is not a device model.
"""

from __future__ import annotations

import argparse
import csv
import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from scipy.integrate import solve_ivp, trapezoid


@dataclass(frozen=True)
class Device:
    vds_rating_v: float = 1200.0
    vds_on_v: float = 2.0
    rds_on_ohm: float = 0.018
    gate_source_charge_c: float = 80e-9
    miller_charge_c: float = 55e-9
    gate_drive_delta_v: float = 15.0
    gate_plateau_v: float = 8.0
    driver_resistance_ohm: float = 1.0
    internal_gate_resistance_ohm: float = 1.2
    coss_effective_f: float = 650e-12
    qrr_at_reference_c: float = 120e-9
    qrr_reference_current_a: float = 50.0


@dataclass(frozen=True)
class Layout:
    commutation_inductance_h: float = 30e-9
    commutation_resistance_ohm: float = 0.025


@dataclass(frozen=True)
class Inverter:
    dc_bus_v: float = 800.0
    phase_current_peak_a: float = 90.0
    switching_frequency_hz: float = 20_000.0
    interleaved_lanes: int = 2
    phases: int = 3
    max_voltage_fraction: float = 0.80
    max_dvdt_v_per_ns: float = 100.0


def validate(device: Device, layout: Layout, inverter: Inverter, gate_resistors_ohm: np.ndarray) -> None:
    positive = {
        "device.vds_rating_v": device.vds_rating_v,
        "device.rds_on_ohm": device.rds_on_ohm,
        "device.gate_source_charge_c": device.gate_source_charge_c,
        "device.vds_on_v": device.vds_on_v,
        "device.miller_charge_c": device.miller_charge_c,
        "device.driver_resistance_ohm": device.driver_resistance_ohm,
        "device.internal_gate_resistance_ohm": device.internal_gate_resistance_ohm,
        "device.gate_drive_delta_v - gate_plateau_v": device.gate_drive_delta_v - device.gate_plateau_v,
        "device.coss_effective_f": device.coss_effective_f,
        "device.qrr_reference_current_a": device.qrr_reference_current_a,
        "layout.commutation_inductance_h": layout.commutation_inductance_h,
        "inverter.dc_bus_v": inverter.dc_bus_v,
        "inverter.phase_current_peak_a": inverter.phase_current_peak_a,
        "inverter.switching_frequency_hz": inverter.switching_frequency_hz,
    }
    for label, value in positive.items():
        if not np.isfinite(value) or value <= 0:
            raise ValueError(f"{label} must be finite and > 0")
    if not np.isfinite(layout.commutation_resistance_ohm) or layout.commutation_resistance_ohm < 0:
        raise ValueError("layout.commutation_resistance_ohm must be finite and >= 0")
    if not isinstance(inverter.interleaved_lanes, int) or not 1 <= inverter.interleaved_lanes <= 12:
        raise ValueError("inverter.interleaved_lanes must be an integer from 1 to 12")
    if not isinstance(inverter.phases, int) or inverter.phases != 3:
        raise ValueError("this model currently supports a three-phase inverter only")
    if not 0 < inverter.max_voltage_fraction <= 1:
        raise ValueError("inverter.max_voltage_fraction must be in (0, 1]")
    if not np.isfinite(inverter.max_dvdt_v_per_ns) or inverter.max_dvdt_v_per_ns <= 0:
        raise ValueError("inverter.max_dvdt_v_per_ns must be finite and > 0")
    if device.gate_drive_delta_v <= device.gate_plateau_v:
        raise ValueError("gate drive must be above the Miller plateau")
    if device.qrr_at_reference_c < 0:
        raise ValueError("device.qrr_at_reference_c must be >= 0")
    if gate_resistors_ohm.ndim != 1 or len(gate_resistors_ohm) < 2:
        raise ValueError("gate-resistance sweep must contain at least two values")
    if not np.all(np.isfinite(gate_resistors_ohm)) or np.any(gate_resistors_ohm <= 0):
        raise ValueError("gate-resistance values must be finite and > 0")
    if np.any(np.diff(gate_resistors_ohm) <= 0):
        raise ValueError("gate-resistance values must be strictly increasing")


def gate_transitions(device: Device, external_gate_resistance_ohm: float) -> tuple[float, float, float]:
    """Return gate plateau current, current-edge time, and Miller-edge time."""
    total_r = (
        external_gate_resistance_ohm
        + device.driver_resistance_ohm
        + device.internal_gate_resistance_ohm
    )
    ig = (device.gate_drive_delta_v - device.gate_plateau_v) / total_r
    return ig, device.gate_source_charge_c / ig, device.miller_charge_c / ig


def _turn_on_energy_j(
    device: Device, inverter: Inverter, lane_current_a: float, t_current_s: float, t_voltage_s: float
) -> tuple[float, np.ndarray, np.ndarray, np.ndarray]:
    """Integrate a two-segment gate-charge overlap waveform (current then voltage)."""
    n = 240
    t1 = np.linspace(0.0, t_current_s, n, endpoint=False)
    i1 = lane_current_a * t1 / t_current_s
    v1 = np.full_like(t1, inverter.dc_bus_v)
    t2 = t_current_s + np.linspace(0.0, t_voltage_s, n + 1)
    i2 = np.full_like(t2, lane_current_a)
    v2 = inverter.dc_bus_v + (device.vds_on_v - inverter.dc_bus_v) * (t2 - t_current_s) / t_voltage_s
    t = np.concatenate((t1, t2))
    current = np.concatenate((i1, i2))
    voltage = np.concatenate((v1, v2))
    energy = float(trapezoid(voltage * current, t))
    qrr = device.qrr_at_reference_c * lane_current_a / device.qrr_reference_current_a
    recovery_proxy = inverter.dc_bus_v * qrr
    return energy + recovery_proxy, t, voltage, current


def _turn_off_transient(
    device: Device,
    layout: Layout,
    inverter: Inverter,
    lane_current_a: float,
    t_current_s: float,
) -> tuple[float, float, float, np.ndarray, np.ndarray, np.ndarray]:
    """Solve a series commutation L-R / effective-Coss switching transient.

    State x=[i_loop, Vds]. The gate-controlled device current ramps down over
    t_current_s; the difference between loop current and device current charges
    effective Coss. The constant-Coss approximation is intentionally explicit.
    """
    omega0 = 1.0 / np.sqrt(layout.commutation_inductance_h * device.coss_effective_f)
    ring_period = 2.0 * np.pi / omega0
    duration = max(t_current_s + 8.0 * ring_period, 8.0 * ring_period)
    time = np.linspace(0.0, duration, 2600)

    def rhs(t: float, state: np.ndarray) -> tuple[float, float]:
        i_loop, vds = state
        i_device = lane_current_a * max(0.0, 1.0 - t / t_current_s)
        di = (inverter.dc_bus_v - layout.commutation_resistance_ohm * i_loop - vds) / layout.commutation_inductance_h
        dv = (i_loop - i_device) / device.coss_effective_f
        return di, dv

    solution = solve_ivp(
        rhs,
        (0.0, duration),
        (lane_current_a, inverter.dc_bus_v),
        t_eval=time,
        method="DOP853",
        rtol=2e-8,
        atol=(1e-8, 1e-5),
        max_step=min(t_current_s, ring_period) / 10.0,
    )
    if not solution.success or solution.y.shape != (2, len(time)):
        raise RuntimeError(f"turn-off transient solver failed: {solution.message}")
    i_loop, vds = solution.y
    i_device = lane_current_a * np.clip(1.0 - time / t_current_s, 0.0, 1.0)
    energy = float(trapezoid(np.maximum(vds, 0.0) * i_device, time))
    dvdt = np.gradient(vds, time)
    didt = lane_current_a / t_current_s
    peak_dvdt = float(np.max(np.abs(dvdt))) / 1e9
    return energy, float(np.max(vds)), peak_dvdt, time, vds, i_device


def evaluate_gate_resistance(
    external_gate_resistance_ohm: float,
    device: Device,
    layout: Layout,
    inverter: Inverter,
) -> dict[str, Any]:
    ig, t_current, t_voltage = gate_transitions(device, external_gate_resistance_ohm)
    lane_current = (2.0 / np.pi) * inverter.phase_current_peak_a / inverter.interleaved_lanes
    e_on, t_on, v_on, i_on = _turn_on_energy_j(device, inverter, lane_current, t_current, t_voltage)
    e_off, peak_vds, peak_dvdt, t_off, v_off, i_off = _turn_off_transient(
        device, layout, inverter, lane_current, t_current
    )
    commutation_didt = lane_current / t_current / 1e9
    switching_devices = 2 * inverter.phases * inverter.interleaved_lanes
    switch_events_per_second = switching_devices * inverter.switching_frequency_hz
    p_switch = switch_events_per_second * (e_on + e_off)
    p_gate = (
        switching_devices
        * inverter.switching_frequency_hz
        * (device.gate_source_charge_c + device.miller_charge_c)
        * device.gate_drive_delta_v
    )
    p_conduction = (
        1.5
        * inverter.phase_current_peak_a**2
        * device.rds_on_ohm
        / inverter.interleaved_lanes
    )
    p_total = p_switch + p_conduction + p_gate
    voltage_limit = device.vds_rating_v * inverter.max_voltage_fraction
    feasible = peak_vds <= voltage_limit and peak_dvdt <= inverter.max_dvdt_v_per_ns
    return {
        "gate_resistance_ohm": external_gate_resistance_ohm,
        "gate_plateau_current_a": ig,
        "current_transition_ns": t_current * 1e9,
        "miller_transition_ns": t_voltage * 1e9,
        "commutation_didt_a_per_ns": commutation_didt,
        "peak_dvdt_v_per_ns": peak_dvdt,
        "peak_vds_v": peak_vds,
        "voltage_limit_v": voltage_limit,
        "turn_on_energy_mj": e_on * 1e3,
        "turn_off_energy_mj": e_off * 1e3,
        "switching_loss_w": p_switch,
        "gate_drive_loss_w": p_gate,
        "conduction_loss_w": p_conduction,
        "total_loss_w": p_total,
        "feasible": bool(feasible),
        "_waveform": {
            "turn_on_time_s": t_on,
            "turn_on_vds_v": v_on,
            "turn_on_device_current_a": i_on,
            "turn_off_time_s": t_off,
            "turn_off_vds_v": v_off,
            "turn_off_device_current_a": i_off,
        },
    }


def sweep(
    gate_resistors_ohm: np.ndarray,
    device: Device | None = None,
    layout: Layout | None = None,
    inverter: Inverter | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
    device, layout, inverter = device or Device(), layout or Layout(), inverter or Inverter()
    gate_resistors_ohm = np.asarray(gate_resistors_ohm, dtype=float)
    validate(device, layout, inverter, gate_resistors_ohm)
    rows = [evaluate_gate_resistance(float(rg), device, layout, inverter) for rg in gate_resistors_ohm]
    feasible_rows = [row for row in rows if row["feasible"]]
    best = min(feasible_rows, key=lambda row: row["total_loss_w"]) if feasible_rows else None
    return rows, best


def _jsonable_row(row: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in row.items() if key != "_waveform"}


def write_results(
    output_dir: Path,
    rows: list[dict[str, Any]],
    best: dict[str, Any] | None,
    device: Device,
    layout: Layout,
    inverter: Inverter,
) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    public_rows = [_jsonable_row(row) for row in rows]
    with (output_dir / "sweep.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(public_rows[0]))
        writer.writeheader()
        writer.writerows(public_rows)
    waveform_row = best or min(rows, key=lambda row: row["total_loss_w"])
    waveform = waveform_row["_waveform"]
    with (output_dir / "transient.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(("event", "time_ns", "vds_v", "device_current_a"))
        for event, time_key, voltage_key, current_key in (
            ("turn_on", "turn_on_time_s", "turn_on_vds_v", "turn_on_device_current_a"),
            ("turn_off", "turn_off_time_s", "turn_off_vds_v", "turn_off_device_current_a"),
        ):
            for t, v, i in zip(waveform[time_key], waveform[voltage_key], waveform[current_key]):
                writer.writerow((event, f"{t * 1e9:.9g}", f"{v:.9g}", f"{i:.9g}"))
    summary = {
        "model": "synthetic constant-Coss commutation-loop screening model",
        "best_feasible_candidate": _jsonable_row(best) if best else None,
        "candidate_count": len(rows),
        "feasible_candidate_count": sum(row["feasible"] for row in rows),
        "device_assumptions": asdict(device),
        "layout_assumptions": asdict(layout),
        "inverter_assumptions": asdict(inverter),
        "results": public_rows,
    }
    (output_dir / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    rg = np.array([row["gate_resistance_ohm"] for row in rows])
    fig, ax1 = plt.subplots(figsize=(8.5, 5.0), constrained_layout=True)
    ax1.plot(rg, [row["total_loss_w"] for row in rows], "o-", label="modeled total loss (W)", color="#165d9c")
    ax1.set_xlabel("External gate resistance (Ω)")
    ax1.set_ylabel("Modeled total loss (W)", color="#165d9c")
    ax1.grid(True, alpha=0.25)
    ax2 = ax1.twinx()
    ax2.plot(rg, [row["peak_vds_v"] for row in rows], "s--", label="peak Vds (V)", color="#c65336")
    ax2.axhline(device.vds_rating_v * inverter.max_voltage_fraction, color="#c65336", linestyle=":", alpha=0.7)
    ax2.set_ylabel("Peak Vds (V)", color="#c65336")
    if best:
        ax1.axvline(best["gate_resistance_ohm"], color="#333333", linestyle=":", alpha=0.6)
    fig.suptitle("SiC gate-resistance sweep — reduced-order synthetic model")
    fig.savefig(output_dir / "tradeoff.svg")
    plt.close(fig)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, help="optional JSON overriding model dataclass fields")
    parser.add_argument("--out", type=Path, default=Path("output/demo"))
    parser.add_argument("--points", type=int, default=20)
    parser.add_argument("--rg-min", type=float, default=0.5)
    parser.add_argument("--rg-max", type=float, default=12.0)
    args = parser.parse_args(argv)
    if args.points < 2 or args.rg_min <= 0 or args.rg_max <= args.rg_min:
        parser.error("require points >= 2 and 0 < rg-min < rg-max")
    device, layout, inverter = Device(), Layout(), Inverter()
    if args.config:
        config = json.loads(args.config.read_text(encoding="utf-8"))
        try:
            device = Device(**config.get("device", {}))
            layout = Layout(**config.get("layout", {}))
            inverter = Inverter(**config.get("inverter", {}))
        except TypeError as exc:
            parser.error(f"unknown or missing config field: {exc}")
    resistances = np.linspace(args.rg_min, args.rg_max, args.points)
    try:
        rows, best = sweep(resistances, device, layout, inverter)
        write_results(args.out, rows, best, device, layout, inverter)
    except (ValueError, RuntimeError) as exc:
        parser.error(str(exc))
    if best:
        print(
            f"best feasible Rg={best['gate_resistance_ohm']:.3g} ohm; "
            f"loss={best['total_loss_w']:.1f} W; peak Vds={best['peak_vds_v']:.1f} V; "
            f"dv/dt={best['peak_dvdt_v_per_ns']:.1f} V/ns"
        )
    else:
        print("No feasible gate resistance in sweep; inspect limits and synthetic assumptions.")
    print(f"Wrote {args.out / 'sweep.csv'}, {args.out / 'summary.json'}, {args.out / 'tradeoff.svg'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
