"""Summary, table and figure for a run."""

from __future__ import annotations

import csv
from dataclasses import asdict
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from .model import NAMES, Config, Segment


def segment_report(segments: list[Segment], r: dict, c: Config, band: float = 0.02) -> list[dict]:
    """How well each part of the run ended, and how long after its start the error stayed within 2 % of rated power."""
    out, start = [], 0
    for s in segments:
        part = slice(start, start + round(s.duration_s / c.dt_s))
        start = part.stop
        ep, eq = r["p_export_w"][part] - r["p_ref_w"][part], r["q_export_var"][part] - r["q_ref_var"][part]
        outside = np.flatnonzero(np.maximum(np.abs(ep), np.abs(eq)) > band * c.rated_power_w)
        settled = 0 if not len(outside) else outside[-1] + 1
        tail = slice(-max(1, len(ep) // 10), None)
        out.append({"start_s": float(r["time_s"][part.start]), **asdict(s), "settled_after_s": None if settled == len(ep) else float(settled * c.dt_s),
                    "final_active_error_w": float(np.abs(ep[tail]).max()), "final_reactive_error_var": float(np.abs(eq[tail]).max()),
                    "final_export_w": float(r["p_export_w"][part][-1]), "final_speed_rad_s": float(r["speed_rad_s"][part][-1])})
    return out


def plot(segments: list[Segment], r: dict, c: Config, path: Path) -> None:
    t = r["time_s"]
    fig, ax = plt.subplots(4, 1, figsize=(10, 9), sharex=True, gridspec_kw={"height_ratios": [1, 2, 1.4, 1.4]})
    ax[0].plot(t, r["wind_m_s"], color="tab:green")
    ax[0].set(ylabel="Wind (m/s)", title="Wind generator: wind step, reactive power step, power cap")
    ax[1].plot(t, r["p_ref_w"] / 1e3, color="k", lw=2, alpha=.5, label="active power requested")
    ax[1].plot(t, r["p_export_w"] / 1e3, color="tab:blue", lw=1, label="active power to the grid")
    ax[1].plot(t, r["turbine_power_w"] / 1e3, color="tab:green", ls="--", lw=1, label="from the wind")
    ax[1].plot(t, r["q_export_var"] / 1e3, color="tab:orange", lw=1, label="reactive power to the grid")
    low, high = min(0, r["q_ref_var"].min()), max(r["p_ref_w"].max(), r["turbine_power_w"].max(), r["q_ref_var"].max())
    ax[1].set(ylabel="Power (kW, kvar)", ylim=(low / 1e3 - .1 * high / 1e3, 1.3 * high / 1e3))
    ax[2].plot(t, r["ir_q_a"], color="tab:purple", label="part that sets active power")
    ax[2].plot(t, r["ir_d_a"], color="tab:red", label="part that sets reactive power")
    ax[2].set_ylabel("Rotor current (A)")
    ax[3].plot(t, r["speed_rad_s"] * c.pole_pairs / c.grid_rad_s * 100, color="tab:cyan", label="speed (% of synchronous)")
    ax[3].plot(t, r["vr_mag_v"], color="tab:brown", label="rotor voltage (V)")
    ax[3].set(xlabel="Time (s)", ylabel="Speed, voltage")
    for a in ax:
        a.grid(alpha=.3)
        if a is not ax[0]:
            a.legend(fontsize=8, ncol=4, loc="upper left" if a is ax[1] else "best")
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=150)
    plt.close(fig)


def write_outputs(segments: list[Segment], r: dict, c: Config, out: Path, every: int = 10) -> dict:
    """The table keeps every tenth step."""
    out.mkdir(parents=True, exist_ok=True)
    with (out / "dfig_profile.csv").open("w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["time_s", *NAMES])
        w.writerows([f"{v:.7g}" for v in row] for row in np.column_stack([r["time_s"], *(r[n] for n in NAMES)])[::every])
    summary = {"claim_boundary": "Synthetic averaged model; not a validated turbine or grid-code design.", "config": asdict(c),
               "segments": segment_report(segments, r, c), "energy_from_wind_mj": float(r["turbine_power_w"].sum() * c.dt_s / 1e6),
               "energy_to_grid_mj": float(r["p_export_w"].sum() * c.dt_s / 1e6), "copper_loss_mj": float(r["copper_loss_w"].sum() * c.dt_s / 1e6),
               "highest_rotor_current_a": float(np.hypot(r["ir_d_a"], r["ir_q_a"]).max()), "highest_rotor_voltage_v": float(r["vr_mag_v"].max()),
               "share_of_time_at_voltage_limit": float(np.mean(r["vr_mag_v"] >= c.rotor_voltage_limit_v * (1 - 1e-9)))}
    (out / "summary.json").write_text(json.dumps(summary, indent=2, allow_nan=False) + "\n")
    plot(segments, r, c, out / "dfig_response.png")
    return summary
