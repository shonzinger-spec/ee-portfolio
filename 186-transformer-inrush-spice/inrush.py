"""Generate and run reduced-order delta-wye transformer inrush Ngspice cases."""

from __future__ import annotations

import argparse
import csv
import json
import math
import shutil
import subprocess
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


@dataclass(frozen=True)
class Transformer:
    rating_mva: float = 2.5
    primary_line_v: float = 13_800.0
    secondary_line_v: float = 480.0
    frequency_hz: float = 60.0
    load_fraction: float = 0.78
    load_power_factor: float = 0.96
    taps_per_phase: int = 3
    tap_load_fraction: float = 0.20
    source_r_ohm: float = 0.20
    source_l_h: float = 0.006
    winding_r_ohm: float = 1.14
    leakage_l_h: float = 0.035
    feeder_r_ohm_per_tap: float = 5.0
    feeder_l_h_per_tap: float = 0.005
    magnetizing_l_unsat_h: float = 42.0
    magnetizing_l_sat_h: float = 0.15
    knee_flux_pu: float = 1.10
    hysteresis_width_pu: float = 0.075
    residual_flux_pu: float = 0.80
    closing_time_s: float = 0.05
    stop_time_s: float = 2.0
    output_step_s: float = 10e-6
    max_step_s: float = 10e-6

    @property
    def turns_ratio(self) -> float:
        # Delta winding voltage to secondary wye phase-to-neutral voltage.
        return self.primary_line_v / (self.secondary_line_v / math.sqrt(3.0))

    @property
    def primary_flux_base_vs(self) -> float:
        return math.sqrt(2.0) * self.primary_line_v / (2.0 * math.pi * self.frequency_hz)

    @property
    def winding_base_ohm(self) -> float:
        # Per-winding base impedance: V_winding^2 / (S/3).
        return self.primary_line_v**2 / (self.rating_mva * 1e6 / 3.0)

    @property
    def load_resistance_ohm(self) -> float:
        """Resistance of the transformer's own reflected load on the winding side."""
        return self.primary_line_v**2 / (self.rating_mva * 1e6 / 3.0 * self.load_fraction / self.load_power_factor)

    @property
    def tap_load_resistance_ohm(self) -> float:
        """Resistance of one distribution-line tap load (same sizing convention)."""
        return self.primary_line_v**2 / (self.rating_mva * 1e6 / 3.0 * self.tap_load_fraction / self.load_power_factor)

    @property
    def winding_rated_current_a(self) -> float:
        # One delta winding carries S/(3*Vwinding).
        return self.rating_mva * 1e6 / (3.0 * self.primary_line_v)


KNEE_SMOOTH_PU = 0.05  # knee rounding half-width in pu of rated flux (numerical regularization)
BRANCH_PHASE_DEG = (30.0, -90.0, 150.0)
PHASE_NAMES = ("A", "B", "C")


def validate(config: Transformer) -> None:
    positive = (
        "rating_mva", "primary_line_v", "secondary_line_v", "frequency_hz", "load_power_factor",
        "source_r_ohm", "source_l_h", "winding_r_ohm", "leakage_l_h", "feeder_r_ohm_per_tap",
        "feeder_l_h_per_tap", "magnetizing_l_unsat_h", "magnetizing_l_sat_h", "knee_flux_pu",
        "stop_time_s", "output_step_s", "max_step_s",
    )
    for field in positive:
        value = getattr(config, field)
        if not np.isfinite(value) or value <= 0:
            raise ValueError(f"{field} must be finite and > 0")
    if not 0 < config.tap_load_fraction <= 1:
        raise ValueError("tap_load_fraction must be in (0, 1]")
    if not 0 < config.load_fraction <= 1:
        raise ValueError("load_fraction must be in (0, 1]")
    if not 0 < config.load_power_factor <= 1:
        raise ValueError("load_power_factor must be in (0, 1]")
    if not isinstance(config.taps_per_phase, int) or not 1 <= config.taps_per_phase <= 8:
        raise ValueError("taps_per_phase must be an integer from 1 to 8")
    if not 0 <= config.residual_flux_pu <= 1.0:
        raise ValueError("residual_flux_pu must be in [0, 1]")
    if not 0 <= config.hysteresis_width_pu < config.knee_flux_pu:
        raise ValueError("hysteresis_width_pu must be in [0, knee_flux_pu)")
    if not np.isfinite(config.closing_time_s) or config.closing_time_s < 2.0 / config.frequency_hz:
        raise ValueError("closing_time_s must leave at least two cycles for the taps to settle before closing")
    if config.stop_time_s <= config.closing_time_s + 3.0 / config.frequency_hz:
        raise ValueError("stop_time_s must extend at least three cycles after breaker closing")
    if config.max_step_s > config.output_step_s or config.output_step_s > 1.0 / (100.0 * config.frequency_hz):
        raise ValueError("output/max step must resolve at least 100 points per power-frequency cycle")


def _format(value: float) -> str:
    return f"{value:.12g}"


def core_current_a(config: Transformer, flux_vs: float) -> float:
    """Static magnetizing current g(lambda): odd, unsat slope 1/Lu, air-core slope 1/Ls above the knee."""
    base = config.primary_flux_base_vs
    knee = config.knee_flux_pu * base
    smooth2 = (KNEE_SMOOTH_PU * base) ** 2
    extra = 0.5 * (
        (flux_vs - knee + math.sqrt((flux_vs - knee) ** 2 + smooth2))
        - (-flux_vs - knee + math.sqrt((-flux_vs - knee) ** 2 + smooth2))
    )
    return flux_vs / config.magnetizing_l_unsat_h + (1.0 / config.magnetizing_l_sat_h - 1.0 / config.magnetizing_l_unsat_h) * extra


def _core_current_expr(config: Transformer, node: str) -> str:
    """The same g(lambda) as an Ngspice behavioral expression of V(node)."""
    base = config.primary_flux_base_vs
    knee = _format(config.knee_flux_pu * base)
    smooth2 = _format((KNEE_SMOOTH_PU * base) ** 2)
    v = f"V({node})"
    return (
        f"{v}/{_format(config.magnetizing_l_unsat_h)}+({_format(1 / config.magnetizing_l_sat_h)}-{_format(1 / config.magnetizing_l_unsat_h)})"
        f"*0.5*(({v}-{knee}+sqrt(({v}-{knee})*({v}-{knee})+{smooth2}))"
        f"-(-{v}-{knee}+sqrt((-{v}-{knee})*(-{v}-{knee})+{smooth2})))"
    )


def residual_flux_vector(config: Transformer, closing_angle_deg: float, residual_flux_pu: float | None = None) -> tuple[float, float, float]:
    """Choose phase residual flux signs aligned with each phase's flux offset."""
    validate(config)
    magnitude_pu = config.residual_flux_pu if residual_flux_pu is None else residual_flux_pu
    if not np.isfinite(magnitude_pu) or not 0 <= magnitude_pu <= 1:
        raise ValueError("residual flux magnitude must be in [0, 1] pu")
    result = []
    for phase_deg in BRANCH_PHASE_DEG:
        angle = math.radians(phase_deg + closing_angle_deg)
        sign = 1.0 if math.cos(angle) >= 0 else -1.0
        result.append(sign * magnitude_pu * config.primary_flux_base_vs)
    return tuple(result)


def render_netlist(
    config: Transformer,
    closing_angle_deg: float,
    output_path: Path,
    residual_flux_pu: float | None = None,
) -> str:
    validate(config)
    if not np.isfinite(closing_angle_deg):
        raise ValueError("closing_angle_deg must be finite")
    residuals = residual_flux_vector(config, closing_angle_deg, residual_flux_pu)
    phase_v_rms = config.primary_line_v
    phase_v_peak = phase_v_rms * math.sqrt(2.0)
    lambda_base = config.primary_flux_base_vs
    lambda_knee = config.knee_flux_pu * lambda_base
    hysteresis = config.hysteresis_width_pu * lambda_base
    hysteresis_tau = hysteresis / phase_v_peak if hysteresis else None
    load_ref_ohm = config.load_resistance_ohm
    out_path = output_path.resolve()
    source_gates = []
    core_sections = []
    tap_sections = []
    voltage_vectors = []
    current_vectors = []
    for idx, phase in enumerate(PHASE_NAMES):
        phase_deg = BRANCH_PHASE_DEG[idx] + closing_angle_deg - 360.0 * config.frequency_hz * config.closing_time_s
        phase_deg = ((phase_deg + 180.0) % 360.0) - 180.0
        # Utility source and shared source impedance feed the distribution line node line_<phase>.
        source_gates.extend([
            f"Vsrc{phase} src_{phase} 0 SIN(0 { _format(phase_v_peak) } {_format(config.frequency_hz)} 0 0 {_format(phase_deg)})",
            f"Rsource{phase} src_{phase} src_r_{phase} {_format(config.source_r_ohm)}",
            f"Lsource{phase} src_r_{phase} line_{phase} {_format(config.source_l_h)}",
        ])
        # Line taps: serial feeder segments, each tap bus carries its own resistive load in parallel on the line.
        prev = f"line_{phase}"
        for tap in range(1, config.taps_per_phase + 1):
            node = f"tap{tap}_{phase}"
            mid = f"seg{tap}_{phase}"
            tap_sections.append(f"Rfeed{tap}_{phase} {prev} {mid} {_format(config.feeder_r_ohm_per_tap)}")
            tap_sections.append(f"Lfeed{tap}_{phase} {mid} {node} {_format(config.feeder_l_h_per_tap)}")
            tap_sections.append(f"Rtap{tap}_{phase} {node} 0 {_format(config.tap_load_resistance_ohm)}")
            voltage_vectors.append(f"v({node})")
            prev = node
        # The transformer breaker hangs off the line node (substation bus, upstream of every tap).
        source_gates.extend([
            f"Vgate{phase} gate_{phase} 0 PWL(0 0 {_format(config.closing_time_s)} 0 {_format(config.closing_time_s + 2e-5)} 1)",
            f"Sclose{phase} line_{phase} sw_{phase} gate_{phase} 0 SWCLOSE",
            f"Vtx{phase} sw_{phase} leak_in_{phase} 0",
            f"Rwinding{phase} leak_in_{phase} pri_{phase} {_format(config.winding_r_ohm)}",
            f"Lleak{phase} pri_{phase} core_{phase} {_format(config.leakage_l_h)}",
        ])
        core_sections.extend([
            f"Cflux{phase} flux_{phase} 0 1 IC={_format(residuals[idx])}",
            f"Bflux{phase} 0 flux_{phase} I=V(core_{phase})",
            f"Rtxload{phase} core_{phase} 0 {_format(config.load_resistance_ohm)}",
        ])
        if hysteresis_tau is not None:
            core_sections.extend([
                f"Chyst{phase} hyst_{phase} 0 1 IC={_format(residuals[idx])}",
                f"Bhyst{phase} 0 hyst_{phase} I=(V(flux_{phase})-V(hyst_{phase}))/{_format(hysteresis_tau)}",
            ])
            magnetizing_flux = f"hyst_{phase}"
        else:
            magnetizing_flux = f"flux_{phase}"
        # i_m = g(lambda) - g(lambda_r)*(1 - gate): zero current at the residual-flux point while the breaker is open.
        # After closing the plain static curve g(lambda) applies, so a DC flux offset decays through the circuit resistance.
        residual_current = core_current_a(config, residuals[idx])
        core_sections.append(
            f"Bmag{phase} core_{phase} 0 I={_core_current_expr(config, magnetizing_flux)}-({_format(residual_current)})*(1-V(gate_{phase}))"
        )
        current_vectors.append(f"i(Vtx{phase})")
    vector_text = " ".join(current_vectors + voltage_vectors + ["v(core_A)", "v(flux_A)"])
    return f"""2.5 MVA delta-wye transformer energization: educational equivalent
* Primary delta is represented as three independent positive-sequence winding branches.
* Nonlinear core uses integrated flux, rate-dependent hysteresis lag state, residual-flux IC, and knee/air-core slopes.
* Magnetizing current is zero at the residual-flux point before the breaker closes (no current through the open breaker).
* Taps are loads in parallel on the 13.8 kV line, fed through serial feeder segments from the shared source impedance.
* The transformer breaker connects to the line node upstream of the taps; the transformer keeps its own reflected resistive load.
.param lambda_knee={_format(lambda_knee)}
.options method=gear maxord=2 reltol=5e-4 abstol=1e-8 itl4=100
.model SWCLOSE SW(Ron=0.05 Roff=1G Vt=0.5 Vh=0.05)
{chr(10).join(source_gates)}
{chr(10).join(core_sections)}
{chr(10).join(tap_sections)}
.control
set wr_singlescale
set wr_vecnames
tran {_format(config.output_step_s)} {_format(config.stop_time_s)} 0 {_format(config.max_step_s)} uic
wrdata {out_path.as_posix()} {vector_text}
quit
.endc
.end
"""


def generate_case(
    config: Transformer,
    closing_angle_deg: float,
    work_dir: Path,
    residual_flux_pu: float | None = None,
) -> tuple[Path, Path]:
    work_dir.mkdir(parents=True, exist_ok=True)
    angle_slug = f"{closing_angle_deg:g}".replace("-", "m").replace(".", "p")
    rem = config.residual_flux_pu if residual_flux_pu is None else residual_flux_pu
    netlist = work_dir / f"case_angle_{angle_slug}_res_{rem:.2f}.cir"
    trace = work_dir / f"case_angle_{angle_slug}_res_{rem:.2f}.dat"
    netlist.write_text(render_netlist(config, closing_angle_deg, trace, residual_flux_pu), encoding="utf-8")
    return netlist, trace


def read_trace(path: Path) -> tuple[list[str], np.ndarray]:
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    nonempty = [line.strip() for line in lines if line.strip()]
    if len(nonempty) < 3:
        raise ValueError(f"Ngspice trace is empty or truncated: {path}")
    header = nonempty[0].split()
    try:
        matrix = np.loadtxt(nonempty[1:], dtype=float)
    except ValueError as exc:
        raise ValueError(f"could not parse Ngspice trace {path}: {exc}") from exc
    if matrix.ndim != 2 or matrix.shape[1] != len(header):
        raise ValueError(f"trace header/data column mismatch in {path}")
    if not np.all(np.isfinite(matrix)) or np.any(np.diff(matrix[:, 0]) <= 0):
        raise ValueError(f"trace contains non-finite values or non-increasing time in {path}")
    return header, matrix


def _window_rms(values: np.ndarray, window: int) -> np.ndarray:
    if window < 2 or len(values) < window:
        raise ValueError("trace is too short for one-cycle RMS")
    squares = np.concatenate(([0.0], np.cumsum(values**2)))
    return np.sqrt((squares[window:] - squares[:-window]) / window)


def analyze_trace(
    trace_path: Path,
    config: Transformer,
    closing_angle_deg: float,
    residual_flux_pu: float | None = None,
) -> tuple[list[dict[str, float]], dict[str, Any]]:
    """Reduce one trace.

    Tap sag is measured against each tap's own pre-close one-cycle RMS (the last full cycle before the breaker
    closes), so steady-state regulation is excluded: sag = (pre_close_rms - min post-close one-cycle rms) / pre_close_rms.
    """
    header, data = read_trace(trace_path)
    if len(header) < 1 + 3 + 3 * config.taps_per_phase + 2:
        raise ValueError("trace is missing expected phase/tap/core vectors")
    raw_time = data[:, 0]
    step = config.output_step_s
    time = np.arange(raw_time[0], raw_time[-1] + step * 0.25, step)
    data = np.column_stack([time, *(np.interp(time, raw_time, data[:, col]) for col in range(1, data.shape[1]))])
    cycle = max(2, int(round(1.0 / (config.frequency_hz * step))))
    close_idx = int(round(config.closing_time_s / step))
    if close_idx < cycle or len(time) < close_idx + 3 * cycle:
        raise ValueError("trace needs one cycle before closing and three cycles after")
    pre = slice(close_idx - cycle, close_idx)
    last = slice(len(time) - cycle, len(time))
    n_cycles = (len(time) - close_idx) // cycle
    rep_resid = float(config.residual_flux_pu if residual_flux_pu is None else residual_flux_pu)
    rows = []
    phase_metrics: dict[str, dict[str, float]] = {}
    for phase_idx, phase in enumerate(PHASE_NAMES):
        current = data[:, 1 + phase_idx]  # i(Vtx): positive into the transformer winding
        post = np.abs(current[close_idx:])
        cycle_peaks = [float(np.max(post[k * cycle : (k + 1) * cycle])) for k in range(n_cycles)]
        phase_metrics[phase] = {
            "peak_winding_current_a": float(np.max(post)),
            "peak_winding_current_pu": float(np.max(post) / config.winding_rated_current_a),
            "pre_close_peak_current_a": float(np.max(np.abs(current[:close_idx]))),
            "last_cycle_peak_current_a": float(np.max(np.abs(current[last]))),
            "cycle_peak_current_a": cycle_peaks,
        }
        for tap in range(1, config.taps_per_phase + 1):
            voltage = data[:, 1 + 3 + phase_idx * config.taps_per_phase + tap - 1]
            rms = _window_rms(voltage, cycle)  # rms[i] covers samples i .. i+cycle-1
            pre_rms = float(np.sqrt(np.mean(voltage[pre] ** 2)))
            settled_rms = float(np.sqrt(np.mean(voltage[last] ** 2)))
            min_rms = float(np.min(rms[close_idx : len(rms)]))  # windows lying entirely after closing
            sag = (pre_rms - min_rms) / pre_rms * 100.0
            rows.append({
                "closing_angle_deg": closing_angle_deg,
                "residual_flux_pu": rep_resid,
                "phase": phase,
                "tap": tap,
                "pre_close_rms_v": pre_rms,
                "min_one_cycle_rms_v": min_rms,
                "post_settled_rms_v": settled_rms,
                "sag_pct": sag,
                "peak_voltage_v": float(np.max(np.abs(voltage))),
            })
    worst_phase = max(phase_metrics.values(), key=lambda m: m["peak_winding_current_a"])
    summary = {
        "closing_angle_deg": float(closing_angle_deg),
        "residual_flux_pu": rep_resid,
        "rated_winding_current_a": config.winding_rated_current_a,
        "peak_winding_current_a": worst_phase["peak_winding_current_a"],
        "peak_winding_current_pu": worst_phase["peak_winding_current_pu"],
        "pre_close_peak_current_a": max(m["pre_close_peak_current_a"] for m in phase_metrics.values()),
        "last_cycle_peak_current_a": max(m["last_cycle_peak_current_a"] for m in phase_metrics.values()),
        "cycle_peak_current_a": worst_phase["cycle_peak_current_a"],
        "max_tap_peak_v": max(r["peak_voltage_v"] for r in rows),
        "max_core_node_peak_v": float(np.max(np.abs(data[:, -2]))),
        "pre_close_tap_rms_v_min": min(r["pre_close_rms_v"] for r in rows),
        "pre_close_tap_rms_v_max": max(r["pre_close_rms_v"] for r in rows),
        "minimum_tap_rms_v": min(r["min_one_cycle_rms_v"] for r in rows),
        "maximum_tap_sag_pct": max(r["sag_pct"] for r in rows),
        "phase_metrics": phase_metrics,
        "netlist": str(trace_path.with_suffix(".cir")),
        "trace": str(trace_path),
        "sample_count": int(len(time)),
        "sample_step_s": step,
    }
    return rows, summary


def format_summary_table(summaries: list[dict[str, Any]]) -> str:
    """Per-angle table: peak current, pre-close tap RMS and max sag below that reference."""
    head = f"{'angle_deg':>9} {'resid_pu':>8} {'peak_A':>8} {'peak_pu':>8} {'last_cyc_A':>10} {'preclose_A':>10} {'tap_rms_V':>10} {'min_rms_V':>10} {'max_sag_%':>9}"
    lines = [head]
    for s in summaries:
        lines.append(
            f"{s['closing_angle_deg']:9.1f} {s['residual_flux_pu']:8.2f} {s['peak_winding_current_a']:8.1f} {s['peak_winding_current_pu']:8.2f} "
            f"{s['last_cycle_peak_current_a']:10.1f} {s['pre_close_peak_current_a']:10.4f} {s['pre_close_tap_rms_v_min']:10.1f} "
            f"{s['minimum_tap_rms_v']:10.1f} {s['maximum_tap_sag_pct']:9.3f}"
        )
    return "\n".join(lines)


def run_case(
    config: Transformer,
    closing_angle_deg: float,
    work_dir: Path,
    ngspice: str | None = None,
    residual_flux_pu: float | None = None,
) -> tuple[list[dict[str, float]], dict[str, Any]]:
    executable = ngspice or shutil.which("ngspice") or "/Users/shonzinger/.local/bin/ngspice"
    if not Path(executable).exists() and shutil.which(executable) is None:
        raise FileNotFoundError("ngspice not found; install Ngspice or pass --ngspice PATH")
    netlist, trace = generate_case(config, closing_angle_deg, work_dir, residual_flux_pu)
    log_path = netlist.with_suffix(".log")
    completed = subprocess.run([executable, "-b", str(netlist)], text=True, capture_output=True, timeout=900)
    log = completed.stdout + "\n" + completed.stderr
    log_path.write_text(log, encoding="utf-8")
    if completed.returncode != 0 or "Error:" in log or not trace.exists():
        raise RuntimeError(f"Ngspice failed for {netlist}; inspect {log_path}\n{log[-1200:]}")
    rows, summary = analyze_trace(trace, config, closing_angle_deg, residual_flux_pu)
    summary["netlist"] = str(netlist)
    return rows, summary


def run_sweep(
    config: Transformer | None = None,
    closing_angles_deg: tuple[float, ...] = (0.0, 30.0, 60.0, 90.0, 120.0, 150.0),
    work_dir: Path = Path("output/ngspice"),
    ngspice: str | None = None,
) -> tuple[list[dict[str, float]], list[dict[str, Any]]]:
    config = config or Transformer()
    validate(config)
    if not closing_angles_deg:
        raise ValueError("at least one closing angle is required")
    all_rows: list[dict[str, float]] = []
    summaries = []
    for angle in closing_angles_deg:
        rows, summary = run_case(config, float(angle), work_dir, ngspice)
        all_rows.extend(rows)
        summaries.append(summary)
    return all_rows, summaries


def write_results(output: Path, tap_rows: list[dict[str, float]], summaries: list[dict[str, Any]], config: Transformer) -> None:
    output.mkdir(parents=True, exist_ok=True)
    with (output / "tap_sag.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(tap_rows[0]))
        writer.writeheader()
        writer.writerows(tap_rows)
    payload = {
        "model": "three-branch positive-sequence equivalent: shared source impedance, 13.8 kV line with serial feeder segments and parallel tap loads, transformer breaker at the line node, smooth nonlinear core with lag state",
        "transformer_assumptions": asdict(config),
        "comparison": summaries,
        "worst_case_by_peak_winding_current": max(summaries, key=lambda s: s["peak_winding_current_a"]),
        "limitations": ["delta-wye represented as independent positive-sequence branches", "hysteresis is a single-time-constant rate-dependent proxy, not a calibrated material loop", "saturation knee smoothing is a numerical regularization", "the magnetizing-current offset that nulls current at the residual-flux point is removed when the breaker closes, so remanence acts only as the initial flux", "tap voltages are on the 13.8 kV winding-voltage base of each branch (line-voltage equivalent), not phase-to-neutral", "tap loads are linear resistors; no motor, capacitor-bank or harmonic-resonance behavior", "no coupled three-limb core, material data, measured transformer, or arc/contactor behavior"],
    }
    (output / "summary.json").write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(9, 6), constrained_layout=True)
    angles = [s["closing_angle_deg"] for s in summaries]
    ax1.plot(angles, [s["peak_winding_current_pu"] for s in summaries], "o-", color="#b64b3b")
    ax1.set_ylabel("Peak winding current (pu)")
    ax1.grid(alpha=0.25)
    ax2.plot(angles, [s["maximum_tap_sag_pct"] for s in summaries], "s-", color="#176b87")
    ax2.set_xlabel("Breaker closing point-on-wave (degrees)")
    ax2.set_ylabel("Worst tap sag below pre-close RMS (%)")
    ax2.grid(alpha=0.25)
    fig.suptitle("Synthetic 2.5 MVA transformer energization — Ngspice model")
    fig.savefig(output / "inrush_sweep.svg")
    plt.close(fig)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("output/demo"))
    parser.add_argument("--work-dir", type=Path, default=Path("output/ngspice"))
    parser.add_argument("--angles", default="0,30,60,90,120,150")
    parser.add_argument("--ngspice", default=None)
    parser.add_argument("--residual-pu", type=float, default=None, help="residual flux magnitude in pu (default 0.8)")
    args = parser.parse_args(argv)
    try:
        angles = tuple(float(a.strip()) for a in args.angles.split(",") if a.strip())
        config = Transformer() if args.residual_pu is None else Transformer(residual_flux_pu=args.residual_pu)
        rows, summaries = run_sweep(config, closing_angles_deg=angles, work_dir=args.work_dir, ngspice=args.ngspice)
        write_results(args.out, rows, summaries, config)
    except (ValueError, RuntimeError, FileNotFoundError, subprocess.TimeoutExpired) as exc:
        parser.error(str(exc))
    worst = max(summaries, key=lambda s: s["peak_winding_current_a"])
    print(format_summary_table(summaries))
    print(f"worst modeled case: close={worst['closing_angle_deg']:.1f} deg, peak={worst['peak_winding_current_a']:.1f} A ({worst['peak_winding_current_pu']:.2f} pu), max tap sag={worst['maximum_tap_sag_pct']:.3f}% below pre-close RMS")
    print(f"Wrote {args.out / 'tap_sag.csv'}, {args.out / 'summary.json'}, {args.out / 'inrush_sweep.svg'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
