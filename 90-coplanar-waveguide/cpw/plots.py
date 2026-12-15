from __future__ import annotations

from dataclasses import replace
from pathlib import Path
import numpy as np

from .model import Geometry, evaluate


def write_plots(output: Path, geometry: Geometry, target_ohm: float) -> tuple[float, float]:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    plt.style.use("dark_background")
    widths = np.linspace(max(0.15, geometry.width_mm * 0.4), geometry.width_mm * 1.8, 80)
    gaps = np.linspace(max(0.03, geometry.gap_mm * 0.3), geometry.gap_mm * 2.5, 80)
    z0 = np.empty((len(gaps), len(widths)))
    er = np.empty_like(z0)
    with (output / "geometry_sweep.csv").open("w") as f:
        f.write("width_mm,gap_mm,z0_ohm,epsilon_eff,target_error_ohm\n")
        for i, gap in enumerate(gaps):
            for j, width in enumerate(widths):
                r = evaluate(replace(geometry, width_mm=float(width), gap_mm=float(gap)))
                z0[i, j], er[i, j] = r.characteristic_impedance_ohm, r.effective_permittivity
                f.write(f"{width:.9g},{gap:.9g},{z0[i,j]:.9g},{er[i,j]:.9g},{z0[i,j]-target_ohm:.9g}\n")
    fig, ax = plt.subplots(figsize=(9, 6))
    contour = ax.contourf(widths, gaps, z0, levels=32, cmap="viridis")
    target = ax.contour(widths, gaps, z0, levels=[target_ohm], colors="#ffcc4d", linewidths=2)
    ax.clabel(target, fmt={target_ohm: f"{target_ohm:g} Ω"}, inline=True)
    ax.scatter([geometry.width_mm], [geometry.gap_mm], color="white", edgecolor="black", s=55, label="Nominal geometry")
    ax.set(xlabel="Center trace width (mm)", ylabel="Slot gap (mm)", title="Grounded CPW quasi-static impedance sweep")
    fig.colorbar(contour, ax=ax, label="Characteristic impedance (Ω)")
    ax.legend()
    fig.tight_layout()
    fig.savefig(output / "width_gap_sweep.png", dpi=160)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(9, 5.5))
    for gap in (geometry.gap_mm*0.6, geometry.gap_mm, geometry.gap_mm*1.4, geometry.gap_mm*1.8):
        values = [evaluate(replace(geometry, width_mm=float(w), gap_mm=float(gap))).characteristic_impedance_ohm for w in widths]
        ax.plot(widths, values, label=f"gap {gap:.3f} mm")
    ax.axhline(target_ohm, color="#ffcc4d", linestyle="--", label=f"target {target_ohm:g} Ω")
    ax.axvline(geometry.width_mm, color="white", alpha=.45, linestyle=":")
    ax.set(xlabel="Center trace width (mm)", ylabel="Characteristic impedance (Ω)", title="Width sensitivity at several slot gaps")
    ax.grid(alpha=.25)
    ax.legend()
    fig.tight_layout()
    fig.savefig(output / "width_sensitivity.png", dpi=160)
    plt.close(fig)
    return float(widths[0]), float(widths[-1])
