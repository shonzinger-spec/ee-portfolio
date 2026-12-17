"""Plot the AC traction corridor demo: substation power, pantograph voltage, VUF.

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

from traction.model import Config, PowerSegment, Train, run  # noqa: E402


def load_config(path: Path) -> Config:
    raw = json.loads(path.read_text())
    for key in ("grid_source_impedance_ohm", "transformer_impedance_ohm_secondary",
                "catenary_loop_impedance_ohm_per_km"):
        raw[key] = complex(*raw[key])
    raw["substation_positions_km"] = tuple(raw["substation_positions_km"])
    raw["substation_phase_pairs"] = tuple(raw["substation_phase_pairs"])
    raw["trains"] = tuple(Train(t["name"], t["initial_position_km"], t["speed_m_s"], t["start_s"],
                                tuple(PowerSegment(**s) for s in t["power_segments"]))
                          for t in raw["trains"])
    return Config(**raw)


def main() -> None:
    cfg = load_config(ROOT / "examples" / "demo.json")
    res = run(cfg)
    t = res["time_s"]
    fig, ax = plt.subplots(4, 1, figsize=(10, 9), sharex=True,
                           gridspec_kw={"height_ratios": [1, 1.2, 1.2, 1]})
    for i, tr in enumerate(cfg.trains):
        ax[0].plot(t, res["train_power_w"][:, i] / 1e6, label=tr.name)
    ax[0].axhline(0, color="gray", lw=0.6)
    ax[0].set_ylabel("train power (MW)")
    ax[0].legend(ncol=3, fontsize=8)
    sp = np.array([[z.real for z in row] for row in res["substation_power_va"]]) / 1e6
    for i, pair in enumerate(cfg.substation_phase_pairs):
        ax[1].plot(t, sp[:, i], label=f"SS{i} ({pair}, {cfg.substation_positions_km[i]:g} km)")
    ax[1].set_ylabel("substation active power (MW)")
    ax[1].legend(ncol=3, fontsize=8)
    for i, tr in enumerate(cfg.trains):
        ax[2].plot(t, res["pantograph_voltage_v"][:, i] / 1e3, label=tr.name)
    ax[2].axhline(cfg.traction_voltage_v / 1e3, color="k", ls="--", lw=0.8, label="nominal")
    ax[2].set_ylabel("pantograph voltage (kV)")
    ax[2].legend(ncol=4, fontsize=8)
    ax[3].plot(t, res["vuf_pct"], color="#7d3668")
    ax[3].set_ylabel("110 kV VUF (%)")
    ax[3].set_xlabel("time (s)")
    for a in ax:
        a.grid(alpha=0.3)
    fig.suptitle("25 kV AC traction corridor: loads, substation power, pantograph voltage, unbalance (synthetic)")
    fig.tight_layout()
    out = ROOT / "docs" / "img" / "traction_profile.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=150)
    print(out)


if __name__ == "__main__":
    main()
