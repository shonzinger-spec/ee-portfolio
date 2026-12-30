from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from .model import SimulationConfig, generate_synthetic, run_pipeline


def main() -> None:
    ap = argparse.ArgumentParser(description="Run synthetic multi-cell ISC precursor EKF simulation")
    ap.add_argument("--duration-hours", type=float, default=36.0)
    ap.add_argument("--fault-hour", type=float, default=18.0)
    ap.add_argument("--fault-cell", type=int, default=5)
    ap.add_argument("--out", type=Path, default=Path("output"))
    args = ap.parse_args()
    cfg = SimulationConfig(duration_hours=args.duration_hours, fault_hour=args.fault_hour,
                           fault_cell=args.fault_cell)
    data = generate_synthetic(cfg)
    result = run_pipeline(data, cfg)
    args.out.mkdir(parents=True, exist_ok=True)
    summary = dict(result["summary"])
    healthy = np.arange(cfg.cells) != cfg.fault_cell
    summary["synthetic_evaluation"] = {
        "healthy_cell_capacity_mae_ah": float(np.mean(np.abs(
            result["estimated_capacity_ah"][-1, healthy] - data["capacity_truth_ah"][healthy]))),
        "fault_detection_latency_h": (float(result["time_s"][result["alert_step"][cfg.fault_cell]] / 3600 - cfg.fault_hour)
                                       if result["alert_step"][cfg.fault_cell] >= 0 else None),
        "false_alarms_healthy_cells": int(np.count_nonzero(result["alert_step"][healthy] >= 0)),
    }
    summary["injected_fault"] = {"cell": cfg.fault_cell, "start_hour": cfg.fault_hour,
                                 "resistance_ohm": cfg.fault_resistance_ohm}
    (args.out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    with open(args.out / "trace.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["time_s", "cell", "pack_current_a", "voltage_v", "temperature_c",
                    "estimated_soc", "estimated_capacity_ah", "estimated_self_discharge_resistance_ohm",
                    "truth_self_discharge_resistance_ohm", "voltage_innovation_v",
                    "voltage_consensus_drop_v", "capacity_deviation_pct", "isc_alarm", "voltage_sensor_fault"])
        for k, t in enumerate(result["time_s"]):
            for cell in range(cfg.cells):
                w.writerow([t, cell, data["current_a"][k], data["voltage_v"][k, cell],
                            data["temperature_c"][k, cell], result["state"][k, cell, 0],
                            result["estimated_capacity_ah"][k, cell],
                            result["estimated_self_discharge_resistance_ohm"][k, cell],
                            data["resistance_truth_ohm"][k, cell],
                            result["voltage_innovation_v"][k, cell],
                            result["voltage_consensus_drop_v"][k, cell],
                            result["capacity_deviation_pct"][k, cell], result["alarms"][k, cell],
                            result["voltage_sensor_fault"][k, cell]])
    t_h = result["time_s"] / 3600
    fault = cfg.fault_cell
    fig, ax = plt.subplots(3, 1, figsize=(11, 8), sharex=True, constrained_layout=True)
    ax[0].plot(t_h, data["voltage_v"][:, fault], color="#22577a")
    ax[0].plot(t_h, np.median(data["voltage_v"], axis=1), color="#6c757d", alpha=.65, label="fleet voltage median")
    ax[0].axvline(cfg.fault_hour, ls="--", color="#e76f51", label="injected parameter change")
    ax[0].set_ylabel("Fault-cell voltage (V)"); ax[0].legend(); ax[0].grid(alpha=.25)
    ax[1].semilogy(t_h, result["estimated_self_discharge_resistance_ohm"][:, fault], color="#2a9d8f", label="EKF estimate")
    ax[1].semilogy(t_h, data["resistance_truth_ohm"][:, fault], color="#e76f51", ls="--", label="synthetic truth")
    ax[1].axhline(1 / cfg.isc_conductance_alarm_s, color="#6c757d", ls=":", label="alarm threshold")
    ax[1].set_ylabel("Equivalent resistance (Ω)"); ax[1].legend(); ax[1].grid(alpha=.25)
    ax[2].plot(t_h, result["voltage_consensus_drop_v"][:, fault], color="#bc6c25", label="unexplained voltage loss vs fleet")
    ax[2].axhline(cfg.isc_voltage_consensus_drop_v, ls=":", color="#6c757d", label="consensus threshold")
    ax[2].set_ylabel("Structural deviation (V)"); ax[2].set_xlabel("Time (h)"); ax[2].legend(); ax[2].grid(alpha=.25)
    fig.suptitle("Synthetic ISC precursor — EKF structural estimate")
    fig.savefig(args.out / "isc_estimate.png", dpi=140)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
