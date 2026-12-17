"""Plot the metro stray-current demo at the instant of peak rail potential.

Run from the project folder:  python3 scripts/plot_results.py
Runs the project's own run() on examples/demo.json.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from traction.model import Config, Segment, Train, run  # noqa: E402


def load_config(path: Path) -> Config:
    raw = json.loads(path.read_text())
    raw["train_return_points_km"] = tuple(raw["train_return_points_km"])
    raw["trains"] = tuple(Train(t["name"], t["initial_km"], t["speed_m_s"], t["start_s"],
                                tuple(Segment(**s) for s in t["schedule"])) for t in raw["trains"])
    return Config(**raw)


def main() -> None:
    cfg = load_config(ROOT / "examples" / "demo.json")
    res = run(cfg)
    t, x, y = res["time_s"], res["x_km"], res["y_m"]
    k = int(np.argmax(res["rail_voltage_v"].max(axis=1)))
    fig, ax = plt.subplots(2, 2, figsize=(10, 7))

    for i, tr in enumerate(cfg.trains):
        ax[0, 0].plot(t, res["train_current_a"][:, i], label=f"{tr.name} current")
    ax[0, 0].axvline(t[k], color="gray", ls="--", label=f"snapshot t = {t[k]:g} s")
    ax[0, 0].set(xlabel="time (s)", ylabel="train current (A, + = traction)", title="Train schedule")
    ax[0, 0].legend(fontsize=7)

    for i in sorted({0, k // 2, k, len(t) - 1}):
        ax[0, 1].plot(x, res["rail_voltage_v"][i], label=f"t = {t[i]:g} s")
    ax[0, 1].set(xlabel="track coordinate (km)", ylabel="rail potential (V)", title="Rail potential profile")
    ax[0, 1].legend(fontsize=7, loc="center right")

    im = ax[1, 0].pcolormesh(x, y, res["soil_potential_v"][k].T, shading="auto", cmap="coolwarm")
    ax[1, 0].set(xlabel="track coordinate (km)", ylabel="lateral coordinate (m)",
                 title=f"Soil potential at t = {t[k]:g} s")
    fig.colorbar(im, ax=ax[1, 0], label="potential (V)")

    ax[1, 1].plot(x, res["rail_leakage_a_per_cell"][k] * 1e3, label="rail to rebar leakage")
    ax[1, 1].plot(x, res["rebar_to_soil_a_per_cell"][k] * 1e3, label="rebar to soil (outward +)")
    ax[1, 1].set(xlabel="track coordinate (km)", ylabel="current per cell (mA)",
                 title=f"Leakage currents at t = {t[k]:g} s")
    ax[1, 1].legend(fontsize=7)
    for a in ax.ravel():
        a.grid(alpha=0.3)
    fig.suptitle("Metro depot DC stray-current network, two trains (synthetic)")
    fig.tight_layout()
    out = ROOT / "docs" / "img" / "stray_current.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=150)
    print(out)


if __name__ == "__main__":
    main()
