"""CSV, JSON and SVG output for the shielding-gap example."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from .solver import Result


def write_outputs(result: Result, output: Path) -> dict:
    output.mkdir(parents=True, exist_ok=True)
    c = result.config
    ny, nx = result.envelope_v_m.shape
    x0, x1, y0, y1 = c.enclosure
    peak = float(np.max(result.envelope_v_m))
    normalized_db = 20 * np.log10(np.maximum(result.envelope_v_m / max(peak, np.finfo(float).tiny), 1e-9))
    with (output / "near_field.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["x_m", "y_m", "peak_envelope_v_per_m", "pec_wall"])
        for iy in range(ny):
            for ix in range(nx):
                writer.writerow([f"{ix*c.dx_m:.8g}", f"{iy*c.dx_m:.8g}", f"{result.envelope_v_m[iy, ix]:.9g}", int(result.pec_mask[iy, ix])])
    with (output / "probe_history.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["time_s", "inside_ez_v_per_m", "outside_ez_v_per_m"])
        writer.writerows(zip(result.probe_time_s, result.probe_inside_v_m, result.probe_outside_v_m))
    summary = {
        "model": "2D_TMZ_Yee_FDTD_free_space_screening_model",
        "claim_boundary": "Synthetic educational simulation only; not a 3D enclosure solver, measured result, or EMI/EMC compliance assessment.",
        "grid": {"nx": c.nx, "ny": c.ny, "dx_m": c.dx_m, "dt_s": c.dt_s,
                 "courant_fraction": c.courant_fraction, "steps": result.steps_completed,
                 "frequency_hz": c.frequency_hz, "cells_per_free_space_wavelength": 299_792_458.0 / c.frequency_hz / c.dx_m},
        "geometry": {"enclosure_indices_x0_x1_y0_y1": list(c.enclosure), "gap_width_cells": c.gap_width_cells,
                     "gap_width_m": c.gap_width_cells*c.dx_m, "pec_wall_count": int(np.count_nonzero(result.pec_mask))},
        "source": {"type": "soft z-directed sinusoidal current with exponential ramp", "xy_indices": list(c.source_xy),
                   "current_density_a_per_m2": c.source_current_a_m2},
        "peak_envelope_v_per_m": peak,
        "max_inside_v_per_m": result.max_inside_v_m,
        "max_outside_v_per_m": result.max_outside_v_m,
        "outside_to_inside_peak_ratio": result.leakage_ratio,
        "boundary": "first-order Mur absorbing condition on the outer computational boundary; approximate at oblique incidence",
    }
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    fig, ax = plt.subplots(figsize=(9, 6))
    im = ax.imshow(normalized_db, origin="lower", extent=(0, nx*c.dx_m, 0, ny*c.dx_m),
                   cmap="inferno", vmin=-60, vmax=0, interpolation="nearest", aspect="equal")
    ax.contour(result.pec_mask.astype(float), levels=[0.5], colors=["cyan"], linewidths=.65,
               origin="lower", extent=(0, nx*c.dx_m, 0, ny*c.dx_m))
    ax.set(xlabel="x (m)", ylabel="y (m)", title="TMz peak |Ez| envelope around PEC enclosure gap\n(normalized dB; synthetic free-space model)")
    fig.colorbar(im, ax=ax, label="20 log10(|Ez| / global peak) (dB)")
    fig.tight_layout()
    fig.savefig(output / "near_field.svg")
    plt.close(fig)
    return summary
