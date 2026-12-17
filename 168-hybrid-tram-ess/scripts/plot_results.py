"""Plot the hybrid tram storage simulation (demo config) to docs/img/hybrid_split.png.

Run from the project folder: python3 scripts/plot_results.py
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
from traction.model import Config, simulate  # noqa: E402


def load_demand(raw: dict) -> np.ndarray:
    if "duty_segments" in raw:
        dt = raw["dt_s"]
        return np.concatenate([np.full(int(round(s["duration_s"] / dt)), s["power_kw"], dtype=float)
                               for s in raw.pop("duty_segments")])
    return np.asarray(raw.pop("power_demand_kw"), dtype=float)


def main() -> None:
    raw = json.loads((ROOT / "examples" / "demo.json").read_text())
    demand = load_demand(raw)
    cfg = Config(**raw)
    r = simulate(demand, cfg)
    t = r["time_s"]

    fig, (a1, a2, a3) = plt.subplots(3, 1, figsize=(10, 6), sharex=True,
                                     gridspec_kw={"height_ratios": [2, 1, 1]})
    a1.step(t, r["power_demand_kw"], where="post", color="k", lw=1.6, label="Demand")
    a1.step(t, r["battery_power_kw"], where="post", color="tab:blue", label="Hybrid: battery")
    a1.step(t, r["cap_power_kw"], where="post", color="tab:orange", label="Hybrid: ultracapacitor")
    a1.set_ylabel("Bus power (kW)")
    a1.legend(ncol=3, fontsize=8, loc="upper right")
    a1.grid(alpha=0.3)
    a1.set_title("Hybrid tram storage: battery / ultracapacitor power split (demo duty cycle)")

    a2.step(t, r["battery_power_kw"], where="post", color="tab:blue", label="Hybrid battery")
    a2.step(t, r["battery_only_power_kw"], where="post", color="tab:red", ls="--", label="Battery-only baseline")
    a2.set_ylabel("Battery power (kW)")
    a2.legend(fontsize=8, loc="upper right")
    a2.grid(alpha=0.3)

    a3.plot(t, r["battery_soc"], color="tab:blue", label="Battery SOC (hybrid)")
    a3.plot(t, r["battery_only_soc"], color="tab:red", ls="--", label="Battery SOC (battery-only)")
    a3.plot(t, r["cap_soc"], color="tab:orange", label="Ultracapacitor SOC")
    a3.set_ylabel("State of charge (-)")
    a3.set_xlabel("Time (s)")
    a3.legend(ncol=3, fontsize=8, loc="best")
    a3.grid(alpha=0.3)

    fig.tight_layout()
    out = ROOT / "docs" / "img" / "hybrid_split.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=150)
    print(out)


if __name__ == "__main__":
    main()
