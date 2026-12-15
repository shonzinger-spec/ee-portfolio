"""Readers and report writers for SPICE transient reflection analysis."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from .model import Waveform


def read_csv(path: Path) -> Waveform:
    with path.open(newline="") as f:
        reader = csv.DictReader(f)
        required = {"time_s", "voltage_v", "current_a"}
        if not reader.fieldnames or not required.issubset(reader.fieldnames):
            raise ValueError(f"CSV must contain columns: {', '.join(sorted(required))}")
        rows = list(reader)
    if not rows:
        raise ValueError("CSV contains no samples")
    waveform = Waveform(np.array([float(r["time_s"]) for r in rows]),
                        np.array([float(r["voltage_v"]) for r in rows]),
                        np.array([float(r["current_a"]) for r in rows]))
    waveform.validate()
    return waveform


def read_wrdata(path: Path) -> Waveform:
    """Read ngspice `wrdata` with `wr_singlescale`, time, v(probe), i(vsense)."""
    lines = path.read_text().splitlines()
    if len(lines) < 3:
        raise ValueError("ngspice wrdata file is empty or incomplete")
    values = np.loadtxt(lines[1:], dtype=np.float64)
    if values.ndim == 1:
        values = values.reshape(1, -1)
    if values.shape[1] != 3:
        raise ValueError("wrdata must have three columns: time, probe voltage, sense current")
    waveform = Waveform(values[:, 0], values[:, 1], values[:, 2])
    waveform.validate()
    return waveform


def write_report(result: dict, output: Path) -> dict:
    output.mkdir(parents=True, exist_ok=True)
    t = result["time_s"]
    gamma = result["gamma"]
    vswr = result["vswr"]
    with (output / "reflection_analysis.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["time_s", "incident_v", "reflected_v", "gamma_real", "gamma_imag",
                         "gamma_magnitude", "vswr", "over_limit"])
        for i in range(len(t)):
            writer.writerow([f"{t[i]:.10g}", f"{result['incident_v'][i]:.9g}", f"{result['reflected_v'][i]:.9g}",
                             f"{gamma[i].real:.9g}", f"{gamma[i].imag:.9g}", f"{result['gamma_abs'][i]:.9g}",
                             "infinite" if np.isinf(vswr[i]) else ("" if np.isnan(vswr[i]) else f"{vswr[i]:.9g}"),
                             int(np.isinf(vswr[i]) or (np.isfinite(vswr[i]) and vswr[i] > result["vswr_limit"]))])
    finite_vswr = vswr[np.isfinite(vswr)]
    finite_gamma = result["gamma_abs"][np.isfinite(result["gamma_abs"])]
    summary = {
        "model": "transient_port_wave_decomposition_and_rolling_gamma",
        "claim_boundary": "Single-reference-plane SPICE waveform post-processing; not a distributed location extractor, measured SI result, or compliance test.",
        "sample_count": int(len(t)), "sample_interval_s": result["sample_interval_s"],
        "duration_s": float(t[-1] - t[0]), "reference_impedance_ohm": result["z0_ohm"],
        "rolling_window_samples": result["window_samples"], "rolling_window_s": result["window_samples"] * result["sample_interval_s"],
        "vswr_limit": result["vswr_limit"],
        "maximum_finite_gamma_magnitude": None if not len(finite_gamma) else float(np.max(finite_gamma)),
        "maximum_finite_vswr": None if not len(finite_vswr) else float(np.max(finite_vswr)),
        "unbounded_vswr_window_count": int(np.isinf(vswr).sum()),
        "low_incident_energy_window_count": int(np.isnan(vswr).sum()),
        "violation_intervals": result["violations"],
    }
    (output / "summary.json").write_text(json.dumps(summary, indent=2, allow_nan=False) + "\n")
    fig, axes = plt.subplots(2, 1, figsize=(9, 6), sharex=True)
    time_ns = t * 1e9
    axes[0].plot(time_ns, result["gamma_abs"], color="#125b9a")
    axes[0].set_ylabel("|Γ| (rolling)")
    axes[0].grid(True, alpha=.3)
    axes[1].plot(time_ns, np.minimum(vswr, 10), color="#9a4f12")
    axes[1].axhline(result["vswr_limit"], color="#b22222", ls="--", label="VSWR limit")
    axes[1].set(xlabel="Time (ns)", ylabel="VSWR (clipped at 10)")
    axes[1].legend()
    axes[1].grid(True, alpha=.3)
    fig.suptitle("Rolling transient reflection analysis")
    fig.tight_layout()
    fig.savefig(output / "reflection_vswr.svg")
    plt.close(fig)
    return summary
