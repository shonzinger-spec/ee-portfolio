"""CSV, JSON and plot output for the shielding-gap example."""

from __future__ import annotations

import csv
from dataclasses import asdict, replace
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from .solver import Config, Result, outside, shielding_db, simulate


def write_csv(path: Path, header, rows) -> None:
    with path.open("w", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(header)
        writer.writerows([f"{v:.6g}" if isinstance(v, float) else v for v in row] for row in rows)


def write_outputs(free: Result, boxed: Result, output: Path) -> dict:
    """`free` is the same source without the box."""
    output.mkdir(parents=True, exist_ok=True)
    c = boxed.config
    shielding = shielding_db(free, boxed)
    region = outside(c)
    write_csv(output / "near_field.csv", ["x_m", "y_m", "amplitude_v_per_m", "amplitude_without_box_v_per_m", "metal"],
              ((ix * c.dx_m, iy * c.dx_m, float(boxed.amplitude_v_m[iy, ix]), float(free.amplitude_v_m[iy, ix]), int(boxed.metal[iy, ix]))
               for iy in range(c.ny) for ix in range(c.nx)))
    write_csv(output / "probe_history.csv", ["time_s", "inside_ez_v_per_m", "outside_gap_ez_v_per_m", "far_ez_v_per_m"],
              zip(boxed.history_time_s.tolist(), *(boxed.history_v_m[k].tolist() for k in ("inside", "gap", "far"))))
    x, y = c.probes["far"]
    summary = {
        "claim_boundary": "Synthetic 2D simulation only; not a 3D enclosure solver, measured result, or EMI/EMC compliance assessment.",
        "config": asdict(c), "time_step_s": c.dt_s, "cells_per_wavelength": c.cells_per_wavelength, "gap_width_m": c.gap_width_cells * c.dx_m,
        "settled": free.settled and boxed.settled, "steps": {"with_box": boxed.steps, "without_box": free.steps},
        "last_change_between_windows": {"with_box": boxed.last_change, "without_box": free.last_change},
        "amplitude_v_per_m": {k: {"with_box": boxed.at(k), "without_box": free.at(k)} for k in c.probes},
        "shielding_at_far_probe_db": float(shielding[y, x]),
        "shielding_outside_db": {"lowest": float(shielding[region].min()), "median": float(np.median(shielding[region]))},
    }
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    fig, axs = plt.subplots(1, 2, figsize=(12, 4.6), sharey=True, layout="constrained")
    top = free.amplitude_v_m[region].max()
    for ax, r, title in ((axs[0], free, "Without the box"), (axs[1], boxed, f"With the box: {shielding[y, x]:.0f} dB weaker at the probe")):
        image = ax.imshow(20 * np.log10(np.maximum(r.amplitude_v_m / top, 1e-9)), origin="lower", extent=(0, c.nx * c.dx_m, 0, c.ny * c.dx_m),
                          cmap="inferno", vmin=-60, vmax=20, interpolation="nearest")
        if r.metal.any():
            shown = np.ma.masked_where(~r.metal, r.metal)
            ax.imshow(shown, origin="lower", extent=(0, c.nx * c.dx_m, 0, c.ny * c.dx_m), cmap="cool", vmin=0, vmax=2, interpolation="nearest")
        ax.plot((x + .5) * c.dx_m, (y + .5) * c.dx_m, "o", mfc="none", color="white")
        ax.set(xlabel="x (m)", title=title)
    axs[0].set_ylabel("y (m)")
    fig.colorbar(image, ax=axs, label="Field (dB, 0 = strongest outside without box)")
    fig.savefig(output / "near_field.png", dpi=140)
    plt.close(fig)
    return summary


def write_study(config: Config, output: Path, gaps=(3, 9, 15, 25), frequencies=tuple(1e6 * f for f in range(600, 1201, 50))) -> list[dict]:
    """Shielding at the far probe for several gaps and frequencies."""
    output.mkdir(parents=True, exist_ok=True)
    rows = []
    for frequency in frequencies:
        c = replace(config, frequency_hz=float(frequency))
        free = simulate(c, "none")
        for gap in gaps:
            boxed = simulate(replace(c, gap_width_cells=gap))
            x, y = c.probes["far"]
            field = shielding_db(free, boxed)
            rows.append({"frequency_hz": float(frequency), "gap_width_m": gap * c.dx_m, "shielding_at_far_probe_db": float(field[y, x]),
                         "lowest_outside_db": float(field[outside(c)].min()), "settled": free.settled and boxed.settled})
    write_csv(output / "shielding_study.csv", list(rows[0]), (row.values() for row in rows))
    fig, ax = plt.subplots(figsize=(9, 4.4))
    for gap in gaps:
        part = [r for r in rows if r["gap_width_m"] == gap * config.dx_m]
        ax.plot([r["frequency_hz"] / 1e6 for r in part], [r["shielding_at_far_probe_db"] for r in part], "o-", label=f"{1000 * gap * config.dx_m:.0f} mm gap")
    ax.axhline(0, color="0.3", lw=1)
    ax.set(xlabel="Frequency (MHz)", ylabel="Shielding at the far probe (dB)", title="Below zero, the field is stronger with the box than without it")
    ax.legend(fontsize=8)
    ax.grid(alpha=.3)
    fig.tight_layout()
    fig.savefig(output / "shielding_study.png", dpi=140)
    plt.close(fig)
    return rows
